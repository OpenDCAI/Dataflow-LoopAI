import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).parent / "profile/skills/loopai-loop/scripts"))
from token_counts import token_counts


class TokenCountsTest(unittest.TestCase):
    def test_causal_alignment_and_segments(self):
        # Token 0 means both EOS and pad. The second example misses EOS.
        labels = torch.tensor([[-100, -100, 2, 1, 0], [-100, 0, 0, 0, 0]])
        attention = torch.tensor([[1, 1, 1, 1, 1], [1, 1, 0, 0, 0]])
        predictions = torch.tensor([[1, 2, 1, 0, 1], [2, 0, 0, 0, 0]])
        logits = torch.nn.functional.one_hot(predictions, 3).float()
        counts = token_counts(logits, labels, attention_mask=attention,
                              segments={"eos": labels == 0, "reasoning": labels == 2})
        self.assertEqual(counts, {"all": (3, 4), "eos": (1, 2), "reasoning": (1, 1)})

    def test_no_data_and_incompatible_logits(self):
        logits = torch.zeros(1, 3, 4)
        labels = torch.full((1, 3), -100)
        self.assertEqual(token_counts(logits, labels)["all"], (0, 0))
        with self.assertRaises(ValueError):
            token_counts(logits[:, -1:], labels)


if __name__ == "__main__":
    unittest.main()
