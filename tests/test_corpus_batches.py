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
