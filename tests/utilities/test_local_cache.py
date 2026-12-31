"""Test scoped single-flight caches and atomic streaming export publication.

Run python -m unittest tests.utilities.test_local_cache.

Class:
    LocalCacheTests: Exercise synchronous cache and file boundaries.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import sleep
from unittest import TestCase
from unittest.mock import Mock

from dependencies.utility import UtilityDependency
from tests.utilities.abstraction import IUtilityTest


class LocalCacheTests(IUtilityTest, TestCase):
    """Exercise cache limits, concurrent work and private publication.

    Attributes:
        None.

    Methods:
        test_lru_ttl_and_failure() (None): Verify eviction, expiry and failed lookup retries.
        test_concurrent_clear() (None): Detach work originating before invalidation.
        test_shared_work() (None): Verify computation count under concurrent reads.
        test_atomic_write() (None): Verify interrupted writes and no replacement.

    Example:
        None.
    """

    def test_lru_ttl_and_failure(self):
        """Verify eviction, expiry and failed lookup retries.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        provider = UtilityDependency("local_cache").get()
        for ttl, size in ((0, 1), (float("inf"), 1), (1, 0), (1, 0.5)):
            with self.assertRaises(ValueError):
                provider(seconds=ttl, maximum=size)
        cache = provider(maximum=2)
        loader = Mock(side_effect=[1, 2, 3, 4])
        self.assertEqual([cache.get(k, loader) for k in "abacb"], [1, 2, 1, 3, 4])
        short = provider(seconds=0.005)
        self.assertEqual(short.get("x", lambda: 1), 1)
        sleep(0.01)
        self.assertEqual(short.get("x", lambda: 2), 2)
        with self.assertRaises(ValueError):
            cache.get("bad", Mock(side_effect=ValueError("rollback")))
        self.assertEqual(cache.get("bad", lambda: 3), 3)
        with self.assertRaises(RuntimeError):
            cache.get("loop", lambda: cache.get("loop", lambda: 1))

    def test_concurrent_clear(self):
        """Detach work originating before invalidation.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        cache = UtilityDependency("local_cache")()
        started, finish = Event(), Event()
        def before_clear():
            """Hold an outstanding result until the second generation has filled.

            Args:
                None.

            Returns:
                int: Original value.

            Raises:
                AssertionError: The invalidation never completed.
            """
            started.set()
            self.assertTrue(finish.wait(3))
            return 1

        with ThreadPoolExecutor(1) as worker:
            old = worker.submit(cache.get, "key", before_clear)
            try:
                self.assertTrue(started.wait(3))
                cache.clear()
                self.assertEqual(cache.get("key", lambda: 2), 2)
            finally:
                finish.set()
            self.assertEqual(old.result(timeout=3), 1)
        self.assertEqual(cache.get("key", lambda: 3), 2)

    def test_shared_work(self):
        """Verify computation count under concurrent reads.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        cache = UtilityDependency("local_cache")()
        loader = Mock(side_effect=lambda: sleep(0.02) or 42)
        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(lambda _: cache.get("product", loader), range(16)))
        self.assertEqual(answers, [42] * 16)
        loader.assert_called_once_with()

    def test_atomic_write(self):
        """Verify interrupted writes and no replacement.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        writer = UtilityDependency("export").get()
        with TemporaryDirectory() as root:
            target = Path(root) / "output.csv"
            with self.assertRaises(ValueError), writer.destination(target.with_suffix(".exe")):
                self.fail("Unknown extension was accepted")
            with self.assertRaises(RuntimeError), writer.destination(target) as staging:
                staging.write_bytes(b"partial")
                self.assertFalse(target.exists())
                raise RuntimeError("interrupted")
            self.assertEqual(list(Path(root).iterdir()), [])
            with self.assertRaises(FileExistsError), writer.destination(target) as staging:
                staging.write_bytes(b"late")
                target.write_bytes(b"winner")
            self.assertEqual(target.read_bytes(), b"winner")
            with self.assertRaises(FileExistsError), writer.destination(target):
                self.fail("Existing file was overwritten")
