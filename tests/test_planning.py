import unittest
from tools.plan import load, select
from tools.experience import summarize

SAMPLE = dict(run='1',agent='mock',arm='apl',task='T01',revision='abc',outcome='accepted',
              friction='none',input_tokens=10,output_tokens=3,repairs=0,repeated_reads=0)


class Planning(unittest.TestCase):
    def test_coverage(self):
        rows, checks = load()
        self.assertEqual(len(checks),80)
        blank = {i:(False,d) for i,(_,d) in checks.items()}
        self.assertEqual(select(rows,blank)['id'],'A01')
        self.assertEqual(select(rows,blank,'A02')['blocked_by'],['A01'])
        for i in rows[0]['checks']:
            blank[i] = True,blank[i][1]
        self.assertEqual(select(rows,blank,'status')['ready'],['A02','A03'])

    def test_comparison_precedes_expansion(self):
        rows, checks = load()
        pending = {i:(i != 3,d) for i,(_,d) in checks.items()}
        self.assertEqual(select(rows,pending)['id'],'A05')
        self.assertEqual(select(rows,pending,'B01')['blocked_by'],['A05'])
        self.assertEqual(select(rows,pending,'A05')['checks'],{'C03':checks[3][1]})

    def test_failures_count(self):
        b = dict(SAMPLE,run='2',outcome='failed',friction='search')
        self.assertEqual(summarize([SAMPLE,b]),summarize([b,SAMPLE]))
        self.assertEqual(summarize([SAMPLE,b])[0]['tokens_per_accept'],26)
        self.assertIsNone(summarize([b])[0]['tokens_per_accept'])
        self.assertIsNone(summarize([SAMPLE,dict(b,input_tokens=None)])[0]['tokens'])

    def test_rejection(self):
        for bad in [SAMPLE,dict(SAMPLE,run='2',prompt='private'),dict(SAMPLE,run='3',repairs=-1)]:
            with self.assertRaises(ValueError):
                summarize([SAMPLE,bad])
