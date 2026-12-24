"""The offline suite exercises retrieval without requiring PyTorch or network access."""

from contextvars import ContextVar
from threading import Event
import unittest
from unittest.mock import Mock, patch

from genie import catalogue
from genie.cpu_search import CPUWorker
from genie.discovery import PORTION, Ranker, describe, search
from genie.models import Profile


def flat(query, labels, device):
    assert device == "cpu"
    return [0.0] * len(labels)


class Retrieval(unittest.TestCase):
    def lookup(self, query, **profile):
        dishes, _ = search(query, Profile(**profile), Ranker(cpu=flat))
        return dishes

    def test_rice_uses_other_families_when_filtered(self):
        rows = self.lookup("a warm rice dish", allergens=["peanut"])
        self.assertGreaterEqual(len(rows), 2)
        for d in rows:
            self.assertRegex(d.name, "Biryani|Rice")
            self.assertNotIn("peanut", d.allergens)
        self.assertEqual(len(rows), len({PORTION.sub("", d.name) for d in rows}))

    def test_no_duplicate_families_and_explicit_size(self):
        result = self.lookup("large lemon rice")
        self.assertEqual(len(result), 1)
        self.assertIn("(Large)", result[0].name)
        self.assertEqual(
            result[0].restaurant_name,
            catalogue.RESTAURANTS[result[0].restaurant_id]["name"],
        )

    def test_lowest_cost_eligible_offer(self):
        result = self.lookup("lemon rice")
        self.assertEqual(len(result), 1)
        prices = [
            d["price"]
            for d in catalogue.DISHES.values()
            if "Lemon Rice" in d["name"]
            and catalogue.RESTAURANTS[d["restaurant_id"]]["is_open"]
            and catalogue.RESTAURANTS[d["restaurant_id"]]["city"] == "Hyderabad"
            and d["veg_type"] == "veg"
        ]
        self.assertEqual(min(prices), result[0].price)

    def test_more_than_one_description(self):
        for query, city, expected in [
            ("cottage cheese", "Pune", "Paneer"),
            ("steamed breakfast", "Bengaluru", "Idli"),
            ("something sweet", "Delhi", "Desserts"),
            ("rice without peanuts", "Hyderabad", "Biryani"),
        ]:
            with self.subTest(query=query):
                dishes = self.lookup(query, city=city)
                self.assertTrue(dishes)
                for d in dishes:
                    self.assertIn(expected, d.name + " " + d.cuisine)

    def test_unavailable_does_not_call_the_model(self):
        engine = Mock()
        for q in ("chicken biryani", "something sweet", "salad under 10"):
            self.assertFalse(search(q, Profile(), engine)[0])
        engine.scores.assert_not_called()

    def test_only_safe_candidates_reach_ranking(self):
        engine = Ranker(cpu=flat)
        p = Profile(
            city="Pune", diet="jain", allergens=["peanut", "tree_nut"], budget=375
        )
        rows, _ = search("comfort food", p, engine)
        self.assertTrue(rows)
        for d in rows:
            venue = catalogue.RESTAURANTS[d.restaurant_id]
            self.assertEqual(venue["city"], p.city)
            self.assertTrue(venue["is_open"] and d.jain_friendly)
            self.assertEqual(d.veg_type, "veg")
            self.assertFalse(set(p.allergens) & set(d.allergens))
            self.assertLessEqual(d.price, p.budget)

    def test_semantic_scores_break_ties(self):
        def scores(query, labels, device):
            return [0.95 if "Veg Dum" in text else 0.2 for text in labels]

        rows, _ = search("rice", Profile(), Ranker(cpu=scores))
        self.assertIn("Veg Dum", rows[0].name)

    def test_specific_dish_beats_generic_alternatives(self):
        rows = self.lookup("paneer biryani")
        self.assertEqual(len(rows), 1)
        self.assertIn("Paneer Biryani", rows[0].name)

    def test_invalid_input(self):
        for value in [" ", "a" * 151, "!!!", "vegan"]:
            with self.assertRaises(ValueError):
                self.lookup(value)


class Devices(unittest.TestCase):
    def ranker(self, gpu, **kwargs):
        engine = Ranker(gpu=gpu, cpu=kwargs.pop("cpu", flat), **kwargs)
        self.addCleanup(engine.pool.shutdown)
        return engine

    def test_gpu_context_and_output(self):
        request = ContextVar("guest")
        request.set("active")

        def gpu(q, labels, deadline):
            return [0.9] if request.get() == "active" else []

        engine = self.ranker(gpu, cpu=Mock(side_effect=AssertionError))
        self.assertEqual(engine.scores("meal", ["a"]), ([0.9], "MiniLM · GPU"))

    def test_quota_failure_cools_down(self):
        gpu = Mock(side_effect=RuntimeError("quota"))
        engine = self.ranker(gpu)
        for _ in range(2):
            result = describe("rice", "Hyderabad", "veg", ["peanut"], 500, engine)
            self.assertIn("MiniLM · CPU (GPU fallback)", result)
            self.assertIn("Biryani", result)
            self.assertNotIn("peanut", result.lower())
        gpu.assert_called_once()

    def test_pending_worker_never_blocks_second_user(self):
        release = Event()

        def slow(query, labels, deadline):
            release.wait(3)
            return [0.8]

        gpu = Mock(side_effect=slow)
        engine = self.ranker(gpu, wait=0.05, cooldown=0)
        self.addCleanup(release.set)
        for q in ("first", "second"):
            values, mode = engine.scores(q, ["x"])
            self.assertEqual(values, [0.0])
            self.assertIn("GPU fallback", mode)
        gpu.assert_called_once()
        release.set()
        engine.pending.result(timeout=2)
        self.assertEqual(engine.scores("new", ["y"])[1], "MiniLM · GPU")

    def test_cpu_button_never_schedules_gpu(self):
        gpu = Mock()
        engine = self.ranker(gpu)
        self.assertEqual(engine.scores("rice", ["a"], cpu_only=True)[1], "MiniLM · CPU")
        gpu.assert_not_called()

    def test_malformed_gpu_scores_retry_on_cpu(self):
        for bad in ([float("nan")], [2.0], [], [0.1, 0.2], None):
            engine = self.ranker(Mock(return_value=bad))
            self.assertEqual(engine.scores("q", ["a"])[0], [0.0])

    def test_missing_weights_give_labeled_keyword_results(self):
        engine = Ranker(cpu=Mock(side_effect=OSError()))
        dishes, mode = search("rice", Profile(allergens=["peanut"]), engine)
        self.assertIn("Keyword", mode)
        self.assertTrue(dishes)
        self.assertTrue(all("Biryani" in d.name for d in dishes))
        self.assertFalse(search("something refreshing", Profile(), engine)[0])


class CPUIsolation(unittest.TestCase):
    @patch("genie.cpu_search.subprocess.Popen")
    def test_worker_is_cached_and_only_accepts_cpu(self, launch):
        process = launch.return_value
        process.poll.return_value = None
        process.stdout.readline.side_effect = ["[0.4]\n", "[0.7]\n"]
        worker = CPUWorker()
        self.addCleanup(worker.close)
        with self.assertRaises(ValueError):
            worker("a", ["b"], "cuda")
        launch.assert_not_called()
        self.assertEqual(worker("rice", ["biryani"], "cpu"), [0.4])
        self.assertEqual(worker("salad", ["greens"], "cpu"), [0.7])
        launch.assert_called_once()
        self.assertEqual(launch.call_args.kwargs["env"]["CUDA_VISIBLE_DEVICES"], "")
        self.assertEqual(process.stdin.write.call_count, 2)

    @patch("genie.cpu_search.subprocess.Popen")
    def test_worker_eof_restarts_on_next_query(self, launch):
        first, second = Mock(), Mock()
        first.stdout.readline.return_value = ""
        second.stdout.readline.return_value = "[0.65]"
        launch.side_effect = [first, second]
        worker = CPUWorker()
        self.addCleanup(worker.close)
        with self.assertRaises(RuntimeError):
            worker("salad", ["greens"], "cpu")
        first.wait.assert_called_once()
        self.assertEqual(worker("rice", ["biryani"], "cpu"), [0.65])
        self.assertEqual(launch.call_count, 2)
