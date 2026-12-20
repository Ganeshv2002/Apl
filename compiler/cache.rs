//! Opt-in local cache. Only the current OS account may publish proof keys.
//! A cache entry never introduces IR. It can only match already parsed tokens.
use std::{env,fs,io::{self,Write},os::unix::fs::{DirBuilderExt,MetadataExt,OpenOptionsExt},
          path::{Path,PathBuf},process::{Command,Stdio}};
use super::{Cache,ir::Program};

pub(super) fn digest(bytes:&[u8])->io::Result<String>{
    let mut child=Command::new("/usr/bin/sha256sum").stdin(Stdio::piped())
        .stdout(Stdio::piped()).spawn()?;
    child.stdin.take().unwrap().write_all(bytes)?;
    let out=child.wait_with_output()?;
    if !out.status.success() || out.stdout.len()<64 {return Err(io::Error::other("Cache digest failed"));}
    Ok(String::from_utf8_lossy(&out.stdout[..64]).into_owned())
}

fn identity(path:&Path)->io::Result<String>{
    let m=fs::metadata(path)?;
    Ok(format!("{}:{}:{}:{}:{}",m.dev(),m.ino(),m.len(),m.ctime(),m.ctime_nsec()))
}

pub struct Store { path:PathBuf, generation:String }
impl Store {
    pub fn open(file:&str)->io::Result<Self>{
        let home=PathBuf::from(env::var_os("HOME").ok_or_else(||io::Error::other("Missing HOME"))?);
        let dir=home.join(".apl-verified-v1");
        if !home.is_absolute(){return Err(io::Error::other("Absolute HOME required"));}
        match fs::DirBuilder::new().mode(0o700).create(&dir) {
            Err(e) if e.kind()!=io::ErrorKind::AlreadyExists=>return Err(e),
            _=>{}
        }
        let meta=fs::symlink_metadata(&dir)?;
        if !meta.is_dir() || meta.mode()&0o077!=0 || meta.uid()!=fs::metadata("/proc/self")?.uid(){
            return Err(io::Error::other("Expected private compiler cache"));
        }
        let maps=fs::read_to_string("/proc/self/maps")?;
        let z3=maps.lines().find(|l|l.contains("/libz3.so."))
            .and_then(|l|l.split_whitespace().nth(5)).ok_or_else(||io::Error::other("Missing Z3 identity"))?;
        let generation=format!("v1 {} {}",identity(Path::new("/proc/self/exe"))?,identity(Path::new(z3))?);
        let path=dir.join(digest(fs::canonicalize(file)?.as_os_str().as_encoded_bytes())?);
        Ok(Self{path,generation})
    }
    fn snapshot(&self,p:&Program)->String {
        let mut s=format!("{}\n",self.generation);
        for name in &p.order {
            s.push_str(&format!("{} {:?}\n",name,p.functions[name].tokens));
        }
        s
    }
    pub fn load(&self,p:&Program)->Cache{
        let mut cache=Cache::new();
        let Ok(data)=fs::read_to_string(&self.path) else {return cache;};
        let Some((hash,body))=data.split_once('\n') else {return cache;};
        if digest(body.as_bytes()).ok().as_deref()!=Some(hash){return cache;}
        let mut rows=body.lines();
        if rows.next()!=Some(&self.generation){return cache;}
        for row in rows {
            let Some((name,key))=row.split_once(' ') else {return Cache::new();};
            if let Some(f)=p.functions.get(name) {
                if format!("{:?}",f.tokens)==key {cache.insert(name.into(),f.tokens.clone());}
            }
        }
        cache
    }
    pub fn save(&self,p:&Program)->io::Result<()> {
        let body=self.snapshot(p);
        let hash=digest(body.as_bytes())?;
        let tmp=self.path.with_extension(std::process::id().to_string());
        let mut handle=fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&tmp)?;
        let result=(||{
            write!(handle,"{hash}\n{body}")?;
            handle.sync_all()?;
            fs::rename(&tmp,&self.path)
        })();
        if result.is_err(){let _=fs::remove_file(tmp);}
        result
    }
}
