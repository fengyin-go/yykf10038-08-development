"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.patrol_route import PatrolRouteService
from app.services.observation import ObservationService
from app.services.illegal_clue import IllegalClueService
from app.services.habitat import HabitatService
from app.services.camera_trap import CameraTrapService
from app.services.sample import SampleService
from app.services.incident import IncidentService
from app.services.community import CommunityService
from app.services.equipment import EquipmentService
from app.services.load_receipt import LoadReceiptService
from app.services.training import TrainingService
from app.services.meteorology import MeteorologyService
from app.services.fire_prevention import FirePreventionService
from app.services.tourism import TourismService
from app.services.research import ResearchService
from app.services.seed_bank import SeedBankService
from app.services.funding import FundingService
from app.services.report import ReportService
from app.services.volunteer import VolunteerService
from app.services.disease import DiseaseService
from app.services.restoration import RestorationService

SERVICES: dict[str, BaseModuleService] = {
    "patrol_route": PatrolRouteService(),
    "observation": ObservationService(),
    "illegal_clue": IllegalClueService(),
    "habitat": HabitatService(),
    "camera_trap": CameraTrapService(),
    "sample": SampleService(),
    "incident": IncidentService(),
    "community": CommunityService(),
    "equipment": EquipmentService(),
    "load_receipt": LoadReceiptService(),
    "training": TrainingService(),
    "meteorology": MeteorologyService(),
    "fire_prevention": FirePreventionService(),
    "tourism": TourismService(),
    "research": ResearchService(),
    "seed_bank": SeedBankService(),
    "funding": FundingService(),
    "report": ReportService(),
    "volunteer": VolunteerService(),
    "disease": DiseaseService(),
    "restoration": RestorationService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
