from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Shipment:
    id: str
    order_id: str
    vehicle_id: str
    route: list[str]            # list of waypoints
    distance_km: float
    estimated_hours: float
    cost_usd: float
    created_at: datetime = field(default_factory=datetime.now)
    delivered_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "order_id": self.order_id,
            "vehicle_id": self.vehicle_id,
            "route": " → ".join(self.route),
            "distance_km": round(self.distance_km, 1),
            "estimated_hours": round(self.estimated_hours, 1),
            "cost_usd": round(self.cost_usd, 2),
            "created_at": self.created_at.isoformat(),
            "delivered_at": self.delivered_at.isoformat() if self.delivered_at else None,
        }
