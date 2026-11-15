import unittest

from .pipeline import extract_sql
from .serving import CONTEXT, MARGIN, MAX_TOKENS, direct_answer, make_body
from ..serving import prompt


class NonThinkingContract(unittest.TestCase):
    def test_direct_sql_and_cte(self):
        self.assertEqual(extract_sql('```sql\nSELECT 1;\n```'),'SELECT 1;')
        self.assertEqual(extract_sql('WITH t AS (SELECT 1 AS n) SELECT n FROM t'),
                         'WITH t AS (SELECT 1 AS n) SELECT n FROM t')

    def test_reasoning_explanations_and_mutations_rejected(self):
        for value in ['<think>reason</think>```sql\nSELECT 1\n```',
                      '<think>\n\n</think>SELECT 1',
                      'Here is the SQL:\n```sql\nSELECT 1\n```',
                      '```sql\nSELECT 1\n```\n```sql\nSELECT 2\n```',
                      'DELETE FROM t', 'SELECT 1; SELECT 2;']:
            with self.subTest(value=value),self.assertRaises(ValueError):
                extract_sql(value)

    def test_native_channels_and_completion_required(self):
        self.assertEqual(direct_answer({'content':'SELECT 1','reasoning_content':None},'stop'),'SELECT 1')
        for message,finish in [({'content':'SELECT 1'},'length'),
                               ({'content':'SELECT 1','reasoning_content':'analysis'},'stop'),
                               ({'content':'<think></think>SELECT 1'},'stop')]:
            with self.assertRaises(ValueError):
                direct_answer(message,finish)

    def test_exact_4k_budget_and_transport_flag(self):
        body = make_body('qwen3-32b',[],{'max_tokens':16000,'chat_template_kwargs':{'enable_thinking':True}},
                         CONTEXT-MAX_TOKENS-MARGIN)
        self.assertEqual(body['max_tokens'],4096)
        self.assertEqual(body['chat_template_kwargs'],{'enable_thinking':False})
        with self.assertRaises(ValueError):
            make_body('qwen3-32b',[],{},CONTEXT-MAX_TOKENS-MARGIN+1)

    def test_reference_fields_never_enter_prompt(self):
        text = prompt(dict(question='Question',evidence='Evidence',schema='Schema',
                           reference_sql=['SECRET_GOLD_SQL'],answer='SECRET_OLD_ANSWER',
                           metadata={'result':'SECRET_GOLD_RESULT'}))
        self.assertNotIn('SECRET',text)


if __name__ == '__main__':
    unittest.main()
