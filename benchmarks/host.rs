use std::{hint::black_box, time::Instant, thread};
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpStream,TcpListener};

// KERNEL

fn row(i: usize) -> (i64,i64,i64) {
    ((i * 7919 % 8000000) as i64, (i * 29 % 10001) as i64, (i * 37 % 1000000) as i64)
}
fn batch(data: &[(i64,i64,i64)]) -> i64 {
    data.iter().map(|&(p,r,c)| payroll(p,r,c)).sum()
}
fn http() {
    let socket = TcpListener::bind("127.0.0.1:0").unwrap();
    let mut client = TcpStream::connect(socket.local_addr().unwrap()).unwrap();
    client.set_nodelay(true).unwrap();
    let (mut server,_) = socket.accept().unwrap();
    server.set_nodelay(true).unwrap();
    let worker = thread::spawn(move || {
        let mut reader = BufReader::new(server.try_clone().unwrap());
        let mut line = String::new();
        for _ in 0..2200 {
            line.clear();
            reader.read_line(&mut line).unwrap();
            let i = line.split_whitespace().nth(1).unwrap()[1..].parse::<usize>().unwrap();
            loop {
                line.clear();
                assert!(reader.read_line(&mut line).unwrap()>0);
                if line == "\r\n" {break}
            }
            let (p,r,c) = row(i);
            let out = payroll(p,r,c).to_string();
            let response = format!("HTTP/1.1 200 OK\r\nContent-Length: {}\r\n\r\n{}",out.len(),out);
            server.write_all(response.as_bytes()).unwrap();
        }
    });
    let mut latency = Vec::with_capacity(2000);
    let mut reader = BufReader::new(client.try_clone().unwrap());
    let mut buf = [0u8;128];
    let requests:Vec<_>=(0..2200).map(|i|{
        let (p,r,c)=row(i);
        let expected=(p*r/10000).min(c).to_string();
        (format!("GET /{} HTTP/1.1\r\nHost: localhost\r\n\r\n",i),
        format!("HTTP/1.1 200 OK\r\nContent-Length: {}\r\n\r\n{}",expected.len(),expected))
    }).collect();
    let mut t=Instant::now();
    for (i,(req,resp)) in requests.iter().enumerate() {
        if i==200 {t=Instant::now();}
        let start=Instant::now();
        client.write_all(req.as_bytes()).unwrap();
        std::io::Read::read_exact(&mut reader,&mut buf[..resp.len()]).unwrap();
        let ns=start.elapsed().as_nanos();
        assert_eq!(&buf[..resp.len()],resp.as_bytes());
        if i>=200 {latency.push(ns);}
    }
    let rps=2000.0/t.elapsed().as_secs_f64();
    worker.join().unwrap();
    latency.sort_unstable();
    println!("http_rps {}\nhttp_p99_us {}",rps,latency[1979] as f64/1000.);
}
fn main(){
    let data:Vec<_>=(0..1000000).map(row).collect();
    for &(p,r,c) in &data {assert_eq!(payroll(p,r,c),(p*r/10000).min(c));}
    let expected=batch(&data);
    for warm in [true,false] {
        let t=Instant::now();
        for _ in 0..5000000 {black_box(payroll(black_box(10005),black_box(500),black_box(400)));}
        let call=t.elapsed().as_nanos() as f64/5000000.;
        let t=Instant::now();
        for i in 0..200000 {
            let (p,r,c)=row(i);
            let x=black_box(Box::new(payroll(p,r,c)));
            black_box(*x);
        }
        let boxed=t.elapsed().as_nanos() as f64/200000.;
        let t=Instant::now();
        for _ in 0..5 {assert_eq!(batch(black_box(&data)),expected);}
        let serial=t.elapsed().as_secs_f64()*200.;
        let t=Instant::now();
        for _ in 0..5 {
            let total:i64=thread::scope(|s|data.chunks(250000).map(|chunk|s.spawn(move||batch(chunk)))
              .collect::<Vec<_>>().into_iter().map(|x|x.join().unwrap()).sum());
            assert_eq!(total,expected);
        }
        let parallel=t.elapsed().as_secs_f64()*200.;
        if !warm {println!("call_ns {}\nbox_ns {}\nserial_ms {}\nparallel_ms {}",call,boxed,serial,parallel);}
    }
    http();
}
