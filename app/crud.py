from typing import List, Optional, Dict, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from app import models, schemas
from app.models import PowerType, VehicleCategory


WEIGHT_COMPONENT_NAMES = {
    "powertrain_weight": "动力系统",
    "battery_system_weight": "动力电池系统",
    "intelligent_config_weight": "智能化配置",
    "body_chassis_reinforce_weight": "车身与底盘强化",
    "sound_insulation_weight": "隔音舒适件",
    "suspension_brake_weight": "悬挂与制动系统",
    "interior_comfort_weight": "内饰舒适性配置",
    "other_weight": "其他",
}


def calculate_weight_ratios(
    weight_component: models.WeightComponent,
    curb_weight: float
) -> Dict[str, float]:
    ratios = {}
    for field, _ in WEIGHT_COMPONENT_NAMES.items():
        value = getattr(weight_component, field, 0)
        ratios[field.replace("_weight", "_ratio")] = round(value / curb_weight * 100, 2) if curb_weight > 0 else 0

    ratios["intelligent_adas_ratio"] = round(weight_component.intelligent_adas_weight / curb_weight * 100, 2) if curb_weight > 0 else 0
    ratios["intelligent_cockpit_ratio"] = round(weight_component.intelligent_cockpit_weight / curb_weight * 100, 2) if curb_weight > 0 else 0
    ratios["intelligent_sensor_ratio"] = round(weight_component.intelligent_sensor_weight / curb_weight * 100, 2) if curb_weight > 0 else 0
    ratios["intelligent_connectivity_ratio"] = round(weight_component.intelligent_connectivity_weight / curb_weight * 100, 2) if curb_weight > 0 else 0

    return ratios


def find_main_weight_contributor(
    weight_component: models.WeightComponent,
    curb_weight: float
) -> Tuple[str, float, float]:
    contributors = []
    for field, name in WEIGHT_COMPONENT_NAMES.items():
        value = getattr(weight_component, field, 0)
        contributors.append((name, value, round(value / curb_weight * 100, 2) if curb_weight > 0 else 0))

    contributors.sort(key=lambda x: x[1], reverse=True)
    return contributors[0]


def convert_weight_with_ratio(
    vehicle: models.Vehicle,
    weight_component: models.WeightComponent
) -> schemas.WeightComponentWithRatio:
    ratios = calculate_weight_ratios(weight_component, vehicle.curb_weight)
    main_name, main_value, main_ratio = find_main_weight_contributor(weight_component, vehicle.curb_weight)

    return schemas.WeightComponentWithRatio(
        **{c.name: getattr(weight_component, c.name) for c in weight_component.__table__.columns},
        **ratios,
        main_weight_contributor=main_name,
        main_weight_contributor_value=main_value,
        main_weight_contributor_ratio=main_ratio
    )


def create_vehicle(db: Session, vehicle_in: schemas.VehicleCreate) -> models.Vehicle:
    db_vehicle = models.Vehicle(
        brand=vehicle_in.brand,
        model=vehicle_in.model,
        model_year=vehicle_in.model_year,
        category=vehicle_in.category,
        power_type=vehicle_in.power_type,
        curb_weight=vehicle_in.curb_weight,
        description=vehicle_in.description
    )
    db.add(db_vehicle)
    db.commit()
    db.refresh(db_vehicle)

    if vehicle_in.weight_component:
        db_weight = models.WeightComponent(
            vehicle_id=db_vehicle.id,
            **vehicle_in.weight_component.model_dump()
        )
        db.add(db_weight)
        db.commit()
        db.refresh(db_weight)

    return db_vehicle


def get_vehicle(db: Session, vehicle_id: int) -> Optional[models.Vehicle]:
    return db.query(models.Vehicle).filter(models.Vehicle.id == vehicle_id).first()


def get_vehicles(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    brand: Optional[str] = None,
    category: Optional[VehicleCategory] = None,
    power_type: Optional[PowerType] = None
) -> List[models.Vehicle]:
    query = db.query(models.Vehicle)
    if brand:
        query = query.filter(models.Vehicle.brand.ilike(f"%{brand}%"))
    if category:
        query = query.filter(models.Vehicle.category == category)
    if power_type:
        query = query.filter(models.Vehicle.power_type == power_type)
    return query.offset(skip).limit(limit).all()


def get_vehicle_with_weight(db: Session, vehicle_id: int) -> Optional[schemas.VehicleWithWeight]:
    vehicle = get_vehicle(db, vehicle_id)
    if not vehicle:
        return None

    weight_component = vehicle.weight_component
    if not weight_component:
        return schemas.VehicleWithWeight(
            **{c.name: getattr(vehicle, c.name) for c in vehicle.__table__.columns},
            weight_component=None
        )

    weight_with_ratio = convert_weight_with_ratio(vehicle, weight_component)
    return schemas.VehicleWithWeight(
        **{c.name: getattr(vehicle, c.name) for c in vehicle.__table__.columns},
        weight_component=weight_with_ratio
    )


def update_vehicle(
    db: Session,
    vehicle_id: int,
    vehicle_in: schemas.VehicleUpdate
) -> Optional[models.Vehicle]:
    db_vehicle = get_vehicle(db, vehicle_id)
    if not db_vehicle:
        return None

    update_data = vehicle_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_vehicle, field, value)

    db.commit()
    db.refresh(db_vehicle)
    return db_vehicle


def delete_vehicle(db: Session, vehicle_id: int) -> bool:
    db_vehicle = get_vehicle(db, vehicle_id)
    if not db_vehicle:
        return False

    if db_vehicle.weight_component:
        db.delete(db_vehicle.weight_component)

    db.delete(db_vehicle)
    db.commit()
    return True


def create_weight_component(
    db: Session,
    vehicle_id: int,
    weight_in: schemas.WeightComponentCreate
) -> Optional[models.WeightComponent]:
    vehicle = get_vehicle(db, vehicle_id)
    if not vehicle:
        return None

    existing = db.query(models.WeightComponent).filter(
        models.WeightComponent.vehicle_id == vehicle_id
    ).first()

    if existing:
        for field, value in weight_in.model_dump().items():
            setattr(existing, field, value)
        db.commit()
        db.refresh(existing)
        return existing

    db_weight = models.WeightComponent(
        vehicle_id=vehicle_id,
        **weight_in.model_dump()
    )
    db.add(db_weight)
    db.commit()
    db.refresh(db_weight)
    return db_weight


def get_vehicles_by_brand_model(
    db: Session,
    brand: str,
    model: str
) -> List[models.Vehicle]:
    return db.query(models.Vehicle).filter(
        models.Vehicle.brand.ilike(f"%{brand}%"),
        models.Vehicle.model.ilike(f"%{model}%")
    ).all()
