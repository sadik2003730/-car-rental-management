import os
import secrets
import unittest
from unittest.mock import MagicMock, patch

from argon2.exceptions import VerifyMismatchError

from app.db.connection import Database, DatabaseError
from app.services.accounts import HASHER, AccountError, encode


class FoundationTests(unittest.TestCase):
    def test_argon2id(self) -> None:
        secret = secrets.token_urlsafe(24)
        first = encode(secret)
        self.assertTrue(first.startswith("$argon2id$"))
        self.assertTrue(first != encode(secret))
        self.assertTrue(HASHER.verify(first, secret))
        with self.assertRaises(VerifyMismatchError):
            HASHER.verify(first, secrets.token_urlsafe(24))
        with self.assertRaises(AccountError):
            encode("")

    def test_wrong_config_rejected(self) -> None:
        for bad in (
            {"DB_PORT": "5432"},
            {"TEST_DB_NAME": "car_rental_dev"},
            {"DB_NAME": "car_rental_test"},
            {"DB_PASSWORD": ""},
            {"DB_HOST": "remote"},
        ):
            with patch.dict(os.environ, bad), self.assertRaises(DatabaseError):
                Database.load("test")

    def test_target_mismatch_prevents_writes(self) -> None:
        with patch("app.db.connection.psycopg.connect") as connect:
            conn = MagicMock()
            connect.return_value.__enter__.return_value = conn
            conn.execute.return_value.fetchone.return_value = (
                "car_rental_dev",
                "car_rental_user",
                5433,
                17,
                "127.0.0.1",
            )
            with (
                self.assertRaises(DatabaseError),
                Database("test", "car_rental_user", secrets.token_urlsafe()).transaction(),
            ):
                self.fail("Identity check was bypassed")
            self.assertEqual(conn.execute.call_count, 1)
