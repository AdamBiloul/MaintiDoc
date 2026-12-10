import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from maintidoc.embeddings import BGE


class CorpusBatchTests(unittest.TestCase):
    def test_large_corpus_preserves_order_and_reuses_complete_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            model = BGE(directory)
            chunks = [{"text": str(index)} for index in range(130)]
            with patch.object(model, "encode", side_effect=lambda values:
                              np.array(values, dtype=np.float32)[:, None]) as encode:
                vectors = model.corpus_vectors(chunks)
                self.assertEqual([len(call.args[0]) for call in encode.call_args_list], [64, 64, 2])
                np.testing.assert_equal(vectors[:, 0], np.arange(130))
                np.testing.assert_equal(model.corpus_vectors(chunks), vectors)
                self.assertEqual(encode.call_count, 3)

    def test_exact_cached_prefix_is_reused_when_extending_corpus(self):
        with tempfile.TemporaryDirectory() as directory:
            model = BGE(directory)
            original = [{"text": "1"}, {"text": "2"}]
            with patch.object(model, "encode", side_effect=lambda values:
                              np.array(values, dtype=np.float32)[:, None]) as encode:
                model.corpus_vectors(original)
                extra = [{"text": "3"}]
                vectors = model.corpus_vectors(original + extra, previous_count=2)
                np.testing.assert_equal(vectors[:, 0], [1, 2, 3])
                self.assertEqual(encode.call_args.args[0], ["3"])
                updated = [{"text": "9"}, original[1], extra[0]]
                vectors = model.corpus_vectors(updated, previous_count=2)
                np.testing.assert_equal(vectors[:, 0], [9, 2, 3])
                self.assertEqual(encode.call_args.args[0], ["9", "2", "3"])
