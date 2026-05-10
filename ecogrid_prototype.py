"""
EcoGrid Energy Prototype
Peer to Peer Renewable Energy Trading Platform

This prototype demonstrates:
1. Smart meter data ingestion
2. Marketplace offer and request matching
3. Trade creation
4. Settlement through buyer and seller wallets
5. Simple event driven communication
6. Basic fitness function checks

Run:
python ecogrid_prototype.py
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional
import uuid


class TradeStatus(str, Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class EventType(str, Enum):
    METER_READING_RECORDED = "MeterReadingRecorded"
    TRADE_MATCHED = "TradeMatched"
    TRADE_COMPLETED = "TradeCompleted"
    PAYMENT_SETTLED = "PaymentSettled"


@dataclass
class Event:
    event_id: str
    event_type: EventType
    payload: dict
    created_at: datetime = field(default_factory=datetime.utcnow)


class EventBus:
    """A simple in memory event bus."""

    def __init__(self) -> None:
        self.events: List[Event] = []

    def publish(self, event_type: EventType, payload: dict) -> Event:
        event = Event(
            event_id=str(uuid.uuid4()),
            event_type=event_type,
            payload=payload,
        )
        self.events.append(event)
        print(f"[EVENT PUBLISHED] {event.event_type}: {event.payload}")
        return event

    def get_events(self, event_type: Optional[EventType] = None) -> List[Event]:
        if event_type is None:
            return self.events
        return [event for event in self.events if event.event_type == event_type]


@dataclass
class User:
    user_id: str
    name: str
    household_id: str


@dataclass
class SmartMeter:
    meter_id: str
    household_id: str
    owner_user_id: str


@dataclass
class MeterReading:
    reading_id: str
    meter_id: str
    generated_kwh: float
    consumed_kwh: float
    timestamp: datetime

    @property
    def excess_kwh(self) -> float:
        return max(0.0, self.generated_kwh - self.consumed_kwh)


@dataclass
class EnergyOffer:
    offer_id: str
    seller_user_id: str
    available_kwh: float
    price_per_kwh: float
    active: bool = True


@dataclass
class EnergyRequest:
    request_id: str
    buyer_user_id: str
    requested_kwh: float
    max_price_per_kwh: float
    active: bool = True


@dataclass
class EnergyTrade:
    trade_id: str
    seller_user_id: str
    buyer_user_id: str
    kwh: float
    price_per_kwh: float
    total_amount: float
    status: TradeStatus = TradeStatus.PENDING


@dataclass
class Wallet:
    user_id: str
    balance: float


@dataclass
class LedgerEntry:
    ledger_id: str
    trade_id: str
    from_user_id: str
    to_user_id: str
    amount: float
    created_at: datetime = field(default_factory=datetime.utcnow)


class SmartMeterService:
    def __init__(self, event_bus: EventBus) -> None:
        self.event_bus = event_bus
        self.meters: Dict[str, SmartMeter] = {}
        self.readings: List[MeterReading] = []

    def register_meter(self, household_id: str, owner_user_id: str) -> SmartMeter:
        meter = SmartMeter(
            meter_id=str(uuid.uuid4()),
            household_id=household_id,
            owner_user_id=owner_user_id,
        )
        self.meters[meter.meter_id] = meter
        return meter

    def record_reading(
        self,
        meter_id: str,
        generated_kwh: float,
        consumed_kwh: float,
    ) -> MeterReading:
        if meter_id not in self.meters:
            raise ValueError("Smart meter not found.")

        if generated_kwh < 0 or consumed_kwh < 0:
            raise ValueError("Energy values cannot be negative.")

        reading = MeterReading(
            reading_id=str(uuid.uuid4()),
            meter_id=meter_id,
            generated_kwh=generated_kwh,
            consumed_kwh=consumed_kwh,
            timestamp=datetime.utcnow(),
        )

        self.readings.append(reading)

        self.event_bus.publish(
            EventType.METER_READING_RECORDED,
            {
                "reading_id": reading.reading_id,
                "meter_id": meter_id,
                "excess_kwh": reading.excess_kwh,
                "timestamp": reading.timestamp.isoformat(),
            },
        )

        return reading


class MarketplaceService:
    def __init__(self, event_bus: EventBus) -> None:
        self.event_bus = event_bus
        self.offers: Dict[str, EnergyOffer] = {}
        self.requests: Dict[str, EnergyRequest] = {}
        self.trades: Dict[str, EnergyTrade] = {}

    def create_offer(
        self,
        seller_user_id: str,
        available_kwh: float,
        price_per_kwh: float,
    ) -> EnergyOffer:
        if available_kwh <= 0:
            raise ValueError("Available energy must be greater than zero.")

        if price_per_kwh <= 0:
            raise ValueError("Price must be greater than zero.")

        offer = EnergyOffer(
            offer_id=str(uuid.uuid4()),
            seller_user_id=seller_user_id,
            available_kwh=available_kwh,
            price_per_kwh=price_per_kwh,
        )

        self.offers[offer.offer_id] = offer
        return offer

    def create_request(
        self,
        buyer_user_id: str,
        requested_kwh: float,
        max_price_per_kwh: float,
    ) -> EnergyRequest:
        if requested_kwh <= 0:
            raise ValueError("Requested energy must be greater than zero.")

        if max_price_per_kwh <= 0:
            raise ValueError("Maximum price must be greater than zero.")

        request = EnergyRequest(
            request_id=str(uuid.uuid4()),
            buyer_user_id=buyer_user_id,
            requested_kwh=requested_kwh,
            max_price_per_kwh=max_price_per_kwh,
        )

        self.requests[request.request_id] = request
        return request

    def match_trade(self, request_id: str) -> Optional[EnergyTrade]:
        if request_id not in self.requests:
            raise ValueError("Energy request not found.")

        request = self.requests[request_id]

        if not request.active:
            return None

        suitable_offers = [
            offer for offer in self.offers.values()
            if offer.active
            and offer.available_kwh >= request.requested_kwh
            and offer.price_per_kwh <= request.max_price_per_kwh
            and offer.seller_user_id != request.buyer_user_id
        ]

        if not suitable_offers:
            return None

        best_offer = sorted(suitable_offers, key=lambda item: item.price_per_kwh)[0]
        total_amount = request.requested_kwh * best_offer.price_per_kwh

        trade = EnergyTrade(
            trade_id=str(uuid.uuid4()),
            seller_user_id=best_offer.seller_user_id,
            buyer_user_id=request.buyer_user_id,
            kwh=request.requested_kwh,
            price_per_kwh=best_offer.price_per_kwh,
            total_amount=total_amount,
        )

        self.trades[trade.trade_id] = trade
        best_offer.available_kwh -= request.requested_kwh
        request.active = False

        if best_offer.available_kwh == 0:
            best_offer.active = False

        self.event_bus.publish(
            EventType.TRADE_MATCHED,
            {
                "trade_id": trade.trade_id,
                "seller_user_id": trade.seller_user_id,
                "buyer_user_id": trade.buyer_user_id,
                "kwh": trade.kwh,
                "total_amount": trade.total_amount,
            },
        )

        return trade

    def complete_trade(self, trade_id: str) -> EnergyTrade:
        if trade_id not in self.trades:
            raise ValueError("Trade not found.")

        trade = self.trades[trade_id]

        if trade.status == TradeStatus.COMPLETED:
            return trade

        trade.status = TradeStatus.COMPLETED

        self.event_bus.publish(
            EventType.TRADE_COMPLETED,
            {
                "trade_id": trade.trade_id,
                "seller_user_id": trade.seller_user_id,
                "buyer_user_id": trade.buyer_user_id,
                "amount": trade.total_amount,
            },
        )

        return trade


class SettlementService:
    def __init__(self, event_bus: EventBus) -> None:
        self.event_bus = event_bus
        self.wallets: Dict[str, Wallet] = {}
        self.ledger: Dict[str, LedgerEntry] = {}
        self.settled_trade_ids: set[str] = set()

    def create_wallet(self, user_id: str, opening_balance: float = 0.0) -> Wallet:
        if opening_balance < 0:
            raise ValueError("Opening balance cannot be negative.")

        wallet = Wallet(user_id=user_id, balance=opening_balance)
        self.wallets[user_id] = wallet
        return wallet

    def settle_trade(self, trade: EnergyTrade) -> LedgerEntry:
        if trade.trade_id in self.settled_trade_ids:
            existing_entries = [
                entry for entry in self.ledger.values()
                if entry.trade_id == trade.trade_id
            ]
            return existing_entries[0]

        buyer_wallet = self.wallets.get(trade.buyer_user_id)
        seller_wallet = self.wallets.get(trade.seller_user_id)

        if buyer_wallet is None:
            raise ValueError("Buyer wallet not found.")

        if seller_wallet is None:
            raise ValueError("Seller wallet not found.")

        if buyer_wallet.balance < trade.total_amount:
            raise ValueError("Buyer has insufficient balance.")

        buyer_wallet.balance -= trade.total_amount
        seller_wallet.balance += trade.total_amount

        ledger_entry = LedgerEntry(
            ledger_id=str(uuid.uuid4()),
            trade_id=trade.trade_id,
            from_user_id=trade.buyer_user_id,
            to_user_id=trade.seller_user_id,
            amount=trade.total_amount,
        )

        self.ledger[ledger_entry.ledger_id] = ledger_entry
        self.settled_trade_ids.add(trade.trade_id)

        self.event_bus.publish(
            EventType.PAYMENT_SETTLED,
            {
                "trade_id": trade.trade_id,
                "from_user_id": trade.buyer_user_id,
                "to_user_id": trade.seller_user_id,
                "amount": trade.total_amount,
            },
        )

        return ledger_entry


class NotificationService:
    def notify(self, message: str) -> None:
        print(f"[NOTIFICATION] {message}")


def run_fitness_functions(
    marketplace_service: MarketplaceService,
    settlement_service: SettlementService,
) -> None:
    """Simple prototype fitness functions."""

    assert marketplace_service is not None
    assert settlement_service is not None

    completed_trade_ids = [
        entry.trade_id for entry in settlement_service.ledger.values()
    ]

    if len(completed_trade_ids) != len(set(completed_trade_ids)):
        raise AssertionError("Fitness function failed: duplicate settlement found.")

    print("[FITNESS PASSED] No duplicate settlements detected.")
    print("[FITNESS PASSED] Core services are available.")


def main() -> None:
    event_bus = EventBus()

    meter_service = SmartMeterService(event_bus)
    marketplace_service = MarketplaceService(event_bus)
    settlement_service = SettlementService(event_bus)
    notification_service = NotificationService()

    seller = User(
        user_id="seller-001",
        name="Solar Homeowner",
        household_id="house-001",
    )

    buyer = User(
        user_id="buyer-001",
        name="Neighbour Buyer",
        household_id="house-002",
    )

    settlement_service.create_wallet(seller.user_id, opening_balance=0.0)
    settlement_service.create_wallet(buyer.user_id, opening_balance=100.0)

    meter = meter_service.register_meter(
        household_id=seller.household_id,
        owner_user_id=seller.user_id,
    )

    reading = meter_service.record_reading(
        meter_id=meter.meter_id,
        generated_kwh=15.0,
        consumed_kwh=6.0,
    )

    marketplace_service.create_offer(
        seller_user_id=seller.user_id,
        available_kwh=reading.excess_kwh,
        price_per_kwh=2.50,
    )

    request = marketplace_service.create_request(
        buyer_user_id=buyer.user_id,
        requested_kwh=5.0,
        max_price_per_kwh=3.00,
    )

    trade = marketplace_service.match_trade(request.request_id)

    if trade is None:
        notification_service.notify("No suitable energy offer was found.")
        return

    notification_service.notify(
        f"Trade matched for {trade.kwh} kWh at {trade.price_per_kwh} per kWh."
    )

    completed_trade = marketplace_service.complete_trade(trade.trade_id)
    ledger_entry = settlement_service.settle_trade(completed_trade)

    notification_service.notify(
        f"Payment settled. Ledger entry created: {ledger_entry.ledger_id}"
    )

    run_fitness_functions(marketplace_service, settlement_service)

    print("\nFinal Wallet Balances")
    for wallet in settlement_service.wallets.values():
        print(f"{wallet.user_id}: {wallet.balance:.2f}")

    print("\nEvents")
    for event in event_bus.get_events():
        print(f"{event.created_at.isoformat()} | {event.event_type} | {event.payload}")


if __name__ == "__main__":
    main()
