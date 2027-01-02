from decimal import Decimal
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

import httpx2

from app.payment_client import (
    PaymentServiceClient,
    PaymentServiceInvalidResponseError,
    PaymentServiceNotFoundError,
    PaymentServiceUnavailableError,
)


PAYMENT = {
    "payment_id": "pay_123",
    "beneficiary_id": "ben_456",
    "source_currency": "AED",
    "destination_currency": "USD",
    "amount": "125.50",
    "status": "PENDING",
}


class PaymentLookupTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.http_client = AsyncMock(spec=httpx2.AsyncClient)
        self.client = PaymentServiceClient(
            "https://payments.test/", self.http_client
        )

    def respond(self, status_code, payload=None, json_error=None):
        response = Mock(spec=httpx2.Response)
        response.status_code = status_code
        response.json.return_value = payload
        if json_error is not None:
            response.json.side_effect = json_error
        self.http_client.get.return_value = response
        return response

    async def test_valid_response_uses_read_only_path(self):
        self.respond(200, PAYMENT)

        result = await self.client.get_payment("pay_123")

        self.assertEqual(result.payment_id, "pay_123")
        self.assertEqual(result.amount, Decimal("125.50"))
        self.http_client.get.assert_awaited_once_with(
            "https://payments.test/payments/pay_123"
        )

    async def test_missing_payment_is_not_found(self):
        response = self.respond(404)

        with self.assertRaisesRegex(PaymentServiceNotFoundError, "pay_missing"):
            await self.client.get_payment("pay_missing")

        response.json.assert_not_called()

    async def test_connection_failure_is_unavailable(self):
        self.http_client.get.side_effect = httpx2.ConnectError("connect failed")

        with self.assertRaises(PaymentServiceUnavailableError):
            await self.client.get_payment("pay_123")

    async def test_timeout_is_unavailable(self):
        self.http_client.get.side_effect = httpx2.TimeoutException("timed out")

        with self.assertRaises(PaymentServiceUnavailableError):
            await self.client.get_payment("pay_123")

    async def test_invalid_success_schema_is_invalid_response(self):
        self.respond(200, {"payment_id": "pay_123"})

        with self.assertRaises(PaymentServiceInvalidResponseError):
            await self.client.get_payment("pay_123")

    async def test_invalid_success_json_is_invalid_response(self):
        self.respond(200, json_error=ValueError("not json"))

        with self.assertRaises(PaymentServiceInvalidResponseError):
            await self.client.get_payment("pay_123")
