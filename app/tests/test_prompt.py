import unittest
from datetime import datetime

from assistant.prompt import BRT, MANUAL, build_messages, employee_block, system_prompt


class PromptTests(unittest.TestCase):
    def test_system_prefix_is_stable_and_long_enough(self):
        first = system_prompt(datetime(2026, 12, 7, 12, 0, 0, tzinfo=BRT))
        second = system_prompt(datetime(2026, 12, 7, 12, 1, 0, tzinfo=BRT))
        self.assertIn("Data e hora atual:", first)
        prefix_chars = 0
        for left, right in zip(first, second):
            if left != right:
                break
            prefix_chars += 1
        serialized_chars = len("<|system|>\n") + prefix_chars
        self.assertGreaterEqual((serialized_chars + 3) // 4, 1024)

    def test_old_variable_prefix_would_not_reach_1024_tokens(self):
        old_first = f"Data e hora atual: {datetime(2026, 12, 7, 12, 0, 0, tzinfo=BRT).isoformat()}\n\n{MANUAL}"
        old_second = f"Data e hora atual: {datetime(2026, 12, 7, 12, 1, 0, tzinfo=BRT).isoformat()}\n\n{MANUAL}"
        common = 0
        for left, right in zip(old_first, old_second):
            if left != right:
                break
            common += 1
        self.assertLess((len("<|system|>\n") + common + 3) // 4, 1024)

    def test_employee_block_minimizes_data(self):
        block = employee_block({"name": "Ana", "cpf": "123", "salary": "R$ 4.000,00",
                                "vacation_days": 18, "benefits": ["vale-refeição"]})
        self.assertIn("Nome: Ana", block)
        self.assertIn("Saldo de férias disponível: 18 dias.", block)
        self.assertIn("Benefícios ativos: vale-refeição", block)
        self.assertNotIn("CPF", block)
        self.assertNotIn("123", block)
        self.assertNotIn("Salário", block)
        self.assertNotIn("4.000", block)


if __name__ == "__main__":
    unittest.main()
