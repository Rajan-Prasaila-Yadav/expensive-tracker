from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from . import views


class ListingTests(TestCase):
    def setUp(self):
        self.db = self.enterContext(patch.object(views, "get_prisma")).return_value
        self.db.transaction.find_many.return_value = []
        self.identity = self.enterContext(patch.object(views, "get_authenticated_user_id"))
        self.identity.return_value = "owner"

    def listing(self, **params):
        return views.TransactionListCreateView().get(SimpleNamespace(query_params=params))

    def test_anonymous_request_skips_query(self):
        self.identity.return_value = None
        self.assertEqual(self.listing().data, {"results": [], "count": 0})
        self.db.transaction.find_many.assert_not_called()

    def test_filter_keeps_owner_and_sort(self):
        self.listing(type="EXPENSE", sort="-amount")
        query = self.db.transaction.find_many.call_args.kwargs
        self.assertEqual(query["where"], {"userId": "owner", "type": "EXPENSE"})
        self.assertEqual(query["order"], {"amount": "desc"})

    def test_all_types_and_unknown_sort(self):
        self.listing(type="all", sort="unknown")
        query = self.db.transaction.find_many.call_args.kwargs
        self.assertEqual(query["where"], {"userId": "owner"})
        self.assertEqual(query["order"], {"date": "desc"})


class ConnectionRecoveryTests(TestCase):
    def test_failed_start_does_not_poison_next_request(self):
        from utils import prisma_client as clients
        from unittest.mock import Mock
        first, second = Mock(), Mock()
        first.connect.side_effect = RuntimeError("unavailable")
        with patch.object(clients, "_client", None), patch.object(
            clients, "Prisma", side_effect=[first, second]
        ), patch.dict(clients.os.environ, {"DATABASE_URL": '"postgresql://localhost/ci"'}):
            with self.assertLogs(clients.__name__, level="ERROR"), self.assertRaises(RuntimeError):
                clients.get_prisma()
            self.assertIsNone(clients._client)
            self.assertIs(clients.get_prisma(), second)
            self.assertEqual(clients.os.environ["DATABASE_URL"], "postgresql://localhost/ci")
            self.assertIs(clients.get_prisma(), second)
            second.connect.assert_called_once()
