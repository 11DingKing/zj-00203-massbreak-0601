from typing import List, Optional, Dict, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func

from app import models, schemas, crud
from app.models import PowerType, VehicleCategory
from app.crud import WEIGHT_COMPONENT_NAMES, convert_weight_with_ratio, find_main_weight_contributor


def get_vehicle_list_with_summary(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    brand: Optional[str] = None,
    category: Optional[VehicleCategory] = None,
    power_type: Optional[PowerType] = None,
    sort_by: Optional[str] = "battery_ratio_desc"
) -> List[schemas.VehicleListItem]:
    vehicles = crud.get_vehicles(db, skip, limit, brand, category, power_type)
    result = []

    for vehicle in vehicles:
        item = schemas.VehicleListItem(
            id=vehicle.id,
            brand=vehicle.brand,
            model=vehicle.model,
            model_year=vehicle.model_year,
            category=vehicle.category,
            power_type=vehicle.power_type,
            curb_weight=vehicle.curb_weight
        )

        if vehicle.weight_component:
            main_name, _, main_ratio = find_main_weight_contributor(
                vehicle.weight_component, vehicle.curb_weight
            )
            battery_ratio = round(
                vehicle.weight_component.battery_system_weight / vehicle.curb_weight * 100, 2
            ) if vehicle.curb_weight > 0 else 0

            item.battery_ratio = battery_ratio
            item.main_contributor = main_name
            item.main_contributor_ratio = main_ratio

        result.append(item)

    if sort_by == "battery_ratio_desc":
        result.sort(key=lambda x: (x.battery_ratio is not None, x.battery_ratio), reverse=True)
    elif sort_by == "battery_ratio_asc":
        result.sort(key=lambda x: (x.battery_ratio is None, x.battery_ratio))
    elif sort_by == "curb_weight_desc":
        result.sort(key=lambda x: x.curb_weight, reverse=True)
    elif sort_by == "curb_weight_asc":
        result.sort(key=lambda x: x.curb_weight)

    return result


def compare_fuel_ev_by_brand_model(
    db: Session,
    brand: str,
    model: str
) -> Optional[schemas.VehicleComparisonResponse]:
    vehicles = crud.get_vehicles_by_brand_model(db, brand, model)
    if len(vehicles) < 2:
        return None

    fuel_vehicles = [v for v in vehicles if v.power_type == PowerType.FUEL and v.weight_component]
    ev_vehicles = [v for v in vehicles if v.power_type == PowerType.EV and v.weight_component]

    if not fuel_vehicles or not ev_vehicles:
        return None

    fuel_vehicle = fuel_vehicles[0]
    ev_vehicle = ev_vehicles[0]

    fuel_wc = fuel_vehicle.weight_component
    ev_wc = ev_vehicle.weight_component

    base_vehicle = fuel_vehicle
    compare_vehicle = ev_vehicle
    base_wc = fuel_wc
    compare_wc = ev_wc

    def create_comparison_item(
        vehicle: models.Vehicle,
        wc: models.WeightComponent,
        base_vehicle: models.Vehicle,
        base_wc: models.WeightComponent,
        is_base: bool
    ) -> schemas.VehicleComparisonItem:
        def calc_ratio(weight: float) -> float:
            return round(weight / vehicle.curb_weight * 100, 2) if vehicle.curb_weight > 0 else 0

        return schemas.VehicleComparisonItem(
            name=f"{vehicle.brand} {vehicle.model}",
            power_type=vehicle.power_type,
            curb_weight=vehicle.curb_weight,
            weight_diff=0 if is_base else vehicle.curb_weight - base_vehicle.curb_weight,

            powertrain_weight=wc.powertrain_weight,
            powertrain_diff=0 if is_base else wc.powertrain_weight - base_wc.powertrain_weight,
            powertrain_ratio=calc_ratio(wc.powertrain_weight),
            battery_system_weight=wc.battery_system_weight,
            battery_system_diff=0 if is_base else wc.battery_system_weight - base_wc.battery_system_weight,
            battery_system_ratio=calc_ratio(wc.battery_system_weight),
            intelligent_config_weight=wc.intelligent_config_weight,
            intelligent_config_diff=0 if is_base else wc.intelligent_config_weight - base_wc.intelligent_config_weight,
            intelligent_config_ratio=calc_ratio(wc.intelligent_config_weight),
            body_chassis_reinforce_weight=wc.body_chassis_reinforce_weight,
            body_chassis_reinforce_diff=0 if is_base else wc.body_chassis_reinforce_weight - base_wc.body_chassis_reinforce_weight,
            body_chassis_reinforce_ratio=calc_ratio(wc.body_chassis_reinforce_weight),
            sound_insulation_weight=wc.sound_insulation_weight,
            sound_insulation_diff=0 if is_base else wc.sound_insulation_weight - base_wc.sound_insulation_weight,
            sound_insulation_ratio=calc_ratio(wc.sound_insulation_weight),
            suspension_brake_weight=wc.suspension_brake_weight,
            suspension_brake_diff=0 if is_base else wc.suspension_brake_weight - base_wc.suspension_brake_weight,
            suspension_brake_ratio=calc_ratio(wc.suspension_brake_weight),
            interior_comfort_weight=wc.interior_comfort_weight,
            interior_comfort_diff=0 if is_base else wc.interior_comfort_weight - base_wc.interior_comfort_weight,
            interior_comfort_ratio=calc_ratio(wc.interior_comfort_weight),
            other_weight=wc.other_weight,
            other_diff=0 if is_base else wc.other_weight - base_wc.other_weight,
            other_ratio=calc_ratio(wc.other_weight)
        )

    vehicle1_item = create_comparison_item(base_vehicle, base_wc, base_vehicle, base_wc, True)
    vehicle2_item = create_comparison_item(compare_vehicle, compare_wc, base_vehicle, base_wc, False)

    weight_diff_summary = {
        "动力系统差": compare_wc.powertrain_weight - base_wc.powertrain_weight,
        "动力电池差": compare_wc.battery_system_weight - base_wc.battery_system_weight,
        "智能化配置差": compare_wc.intelligent_config_weight - base_wc.intelligent_config_weight,
        "车身底盘强化差": compare_wc.body_chassis_reinforce_weight - base_wc.body_chassis_reinforce_weight,
        "隔音舒适件差": compare_wc.sound_insulation_weight - base_wc.sound_insulation_weight,
        "悬挂制动差": compare_wc.suspension_brake_weight - base_wc.suspension_brake_weight,
        "内饰舒适差": compare_wc.interior_comfort_weight - base_wc.interior_comfort_weight,
        "其他差": compare_wc.other_weight - base_wc.other_weight,
    }

    diff_items = [
        ("动力电池系统", compare_wc.battery_system_weight - base_wc.battery_system_weight),
        ("动力系统", compare_wc.powertrain_weight - base_wc.powertrain_weight),
        ("智能化配置", compare_wc.intelligent_config_weight - base_wc.intelligent_config_weight),
        ("车身与底盘强化", compare_wc.body_chassis_reinforce_weight - base_wc.body_chassis_reinforce_weight),
        ("隔音舒适件", compare_wc.sound_insulation_weight - base_wc.sound_insulation_weight),
        ("悬挂与制动系统", compare_wc.suspension_brake_weight - base_wc.suspension_brake_weight),
        ("内饰舒适性配置", compare_wc.interior_comfort_weight - base_wc.interior_comfort_weight),
        ("其他", compare_wc.other_weight - base_wc.other_weight),
    ]
    diff_items.sort(key=lambda x: abs(x[1]), reverse=True)
    biggest_diff_item, biggest_diff_value = diff_items[0]

    comparison_type = f"{base_vehicle.power_type.value}_vs_{compare_vehicle.power_type.value}"

    return schemas.VehicleComparisonResponse(
        vehicle1=vehicle1_item,
        vehicle2=vehicle2_item,
        weight_diff_summary=weight_diff_summary,
        biggest_diff_item=biggest_diff_item,
        biggest_diff_value=biggest_diff_value,
        comparison_type=comparison_type,
        base_vehicle_is_vehicle1=True
    )


def compare_vehicles_by_ids(
    db: Session,
    vehicle_id_1: int,
    vehicle_id_2: int
) -> Optional[schemas.VehicleComparisonResponse]:
    vehicle1 = crud.get_vehicle(db, vehicle_id_1)
    vehicle2 = crud.get_vehicle(db, vehicle_id_2)

    if not vehicle1 or not vehicle2:
        return None
    if not vehicle1.weight_component or not vehicle2.weight_component:
        return None

    base_vehicle = vehicle1
    compare_vehicle = vehicle2
    base_wc = base_vehicle.weight_component
    compare_wc = compare_vehicle.weight_component

    def create_comparison_item(
        vehicle: models.Vehicle,
        wc: models.WeightComponent,
        base_vehicle: models.Vehicle,
        base_wc: models.WeightComponent,
        is_base: bool
    ) -> schemas.VehicleComparisonItem:
        def calc_ratio(weight: float) -> float:
            return round(weight / vehicle.curb_weight * 100, 2) if vehicle.curb_weight > 0 else 0

        return schemas.VehicleComparisonItem(
            name=f"{vehicle.brand} {vehicle.model}",
            power_type=vehicle.power_type,
            curb_weight=vehicle.curb_weight,
            weight_diff=0 if is_base else vehicle.curb_weight - base_vehicle.curb_weight,

            powertrain_weight=wc.powertrain_weight,
            powertrain_diff=0 if is_base else wc.powertrain_weight - base_wc.powertrain_weight,
            powertrain_ratio=calc_ratio(wc.powertrain_weight),
            battery_system_weight=wc.battery_system_weight,
            battery_system_diff=0 if is_base else wc.battery_system_weight - base_wc.battery_system_weight,
            battery_system_ratio=calc_ratio(wc.battery_system_weight),
            intelligent_config_weight=wc.intelligent_config_weight,
            intelligent_config_diff=0 if is_base else wc.intelligent_config_weight - base_wc.intelligent_config_weight,
            intelligent_config_ratio=calc_ratio(wc.intelligent_config_weight),
            body_chassis_reinforce_weight=wc.body_chassis_reinforce_weight,
            body_chassis_reinforce_diff=0 if is_base else wc.body_chassis_reinforce_weight - base_wc.body_chassis_reinforce_weight,
            body_chassis_reinforce_ratio=calc_ratio(wc.body_chassis_reinforce_weight),
            sound_insulation_weight=wc.sound_insulation_weight,
            sound_insulation_diff=0 if is_base else wc.sound_insulation_weight - base_wc.sound_insulation_weight,
            sound_insulation_ratio=calc_ratio(wc.sound_insulation_weight),
            suspension_brake_weight=wc.suspension_brake_weight,
            suspension_brake_diff=0 if is_base else wc.suspension_brake_weight - base_wc.suspension_brake_weight,
            suspension_brake_ratio=calc_ratio(wc.suspension_brake_weight),
            interior_comfort_weight=wc.interior_comfort_weight,
            interior_comfort_diff=0 if is_base else wc.interior_comfort_weight - base_wc.interior_comfort_weight,
            interior_comfort_ratio=calc_ratio(wc.interior_comfort_weight),
            other_weight=wc.other_weight,
            other_diff=0 if is_base else wc.other_weight - base_wc.other_weight,
            other_ratio=calc_ratio(wc.other_weight)
        )

    vehicle1_item = create_comparison_item(base_vehicle, base_wc, base_vehicle, base_wc, True)
    vehicle2_item = create_comparison_item(compare_vehicle, compare_wc, base_vehicle, base_wc, False)

    weight_diff_summary = {
        "动力系统差": compare_wc.powertrain_weight - base_wc.powertrain_weight,
        "动力电池差": compare_wc.battery_system_weight - base_wc.battery_system_weight,
        "智能化配置差": compare_wc.intelligent_config_weight - base_wc.intelligent_config_weight,
        "车身底盘强化差": compare_wc.body_chassis_reinforce_weight - base_wc.body_chassis_reinforce_weight,
        "隔音舒适件差": compare_wc.sound_insulation_weight - base_wc.sound_insulation_weight,
        "悬挂制动差": compare_wc.suspension_brake_weight - base_wc.suspension_brake_weight,
        "内饰舒适差": compare_wc.interior_comfort_weight - base_wc.interior_comfort_weight,
        "其他差": compare_wc.other_weight - base_wc.other_weight,
    }

    diff_items = [
        ("动力电池系统", compare_wc.battery_system_weight - base_wc.battery_system_weight),
        ("动力系统", compare_wc.powertrain_weight - base_wc.powertrain_weight),
        ("智能化配置", compare_wc.intelligent_config_weight - base_wc.intelligent_config_weight),
        ("车身与底盘强化", compare_wc.body_chassis_reinforce_weight - base_wc.body_chassis_reinforce_weight),
        ("隔音舒适件", compare_wc.sound_insulation_weight - base_wc.sound_insulation_weight),
        ("悬挂与制动系统", compare_wc.suspension_brake_weight - base_wc.suspension_brake_weight),
        ("内饰舒适性配置", compare_wc.interior_comfort_weight - base_wc.interior_comfort_weight),
        ("其他", compare_wc.other_weight - base_wc.other_weight),
    ]
    diff_items.sort(key=lambda x: abs(x[1]), reverse=True)
    biggest_diff_item, biggest_diff_value = diff_items[0]

    comparison_type = f"{base_vehicle.power_type.value}_vs_{compare_vehicle.power_type.value}"

    return schemas.VehicleComparisonResponse(
        vehicle1=vehicle1_item,
        vehicle2=vehicle2_item,
        weight_diff_summary=weight_diff_summary,
        biggest_diff_item=biggest_diff_item,
        biggest_diff_value=biggest_diff_value,
        comparison_type=comparison_type,
        base_vehicle_is_vehicle1=True
    )


def get_category_statistics(db: Session) -> schemas.CategoryStatsResponse:
    total_vehicles = db.query(func.count(models.Vehicle.id)).scalar() or 0

    by_power_type_counts = db.query(
        models.Vehicle.power_type,
        func.count(models.Vehicle.id)
    ).group_by(models.Vehicle.power_type).all()

    by_power_type = {pt.value: cnt for pt, cnt in by_power_type_counts}

    all_ev_vehicles = db.query(models.Vehicle).filter(
        models.Vehicle.power_type == PowerType.EV
    ).all()

    ev_vehicles = [v for v in all_ev_vehicles if v.weight_component is not None]

    overall_battery_ratio_sum = 0
    overall_intelligent_ratio_sum = 0
    ev_count = 0

    for v in ev_vehicles:
        if v.curb_weight > 0:
            overall_battery_ratio_sum += v.weight_component.battery_system_weight / v.curb_weight * 100
            overall_intelligent_ratio_sum += v.weight_component.intelligent_config_weight / v.curb_weight * 100
            ev_count += 1

    overall_avg_battery_ratio = round(overall_battery_ratio_sum / ev_count, 2) if ev_count > 0 else 0
    overall_avg_intelligent_ratio = round(overall_intelligent_ratio_sum / ev_count, 2) if ev_count > 0 else 0

    category_results = []
    for category in VehicleCategory:
        all_cat_vehicles = db.query(models.Vehicle).filter(
            models.Vehicle.category == category
        ).all()

        cat_vehicles = [v for v in all_cat_vehicles if v.weight_component is not None]

        if not cat_vehicles:
            continue

        cat_count = len(cat_vehicles)
        total_curb_weight = sum(v.curb_weight for v in cat_vehicles)
        avg_curb_weight = round(total_curb_weight / cat_count, 1)

        battery_ratios = []
        intelligent_ratios = []
        body_ratios = []
        sound_ratios = []
        powertrain_ratios = []

        for v in cat_vehicles:
            if v.curb_weight > 0:
                battery_ratios.append(v.weight_component.battery_system_weight / v.curb_weight * 100)
                intelligent_ratios.append(v.weight_component.intelligent_config_weight / v.curb_weight * 100)
                body_ratios.append(v.weight_component.body_chassis_reinforce_weight / v.curb_weight * 100)
                sound_ratios.append(v.weight_component.sound_insulation_weight / v.curb_weight * 100)
                powertrain_ratios.append(v.weight_component.powertrain_weight / v.curb_weight * 100)

        category_results.append(schemas.CategoryStatsItem(
            category=category,
            vehicle_count=cat_count,
            avg_curb_weight=avg_curb_weight,
            avg_battery_system_ratio=round(sum(battery_ratios) / len(battery_ratios), 2) if battery_ratios else 0,
            avg_intelligent_config_ratio=round(sum(intelligent_ratios) / len(intelligent_ratios), 2) if intelligent_ratios else 0,
            avg_body_chassis_reinforce_ratio=round(sum(body_ratios) / len(body_ratios), 2) if body_ratios else 0,
            avg_sound_insulation_ratio=round(sum(sound_ratios) / len(sound_ratios), 2) if sound_ratios else 0,
            avg_powertrain_ratio=round(sum(powertrain_ratios) / len(powertrain_ratios), 2) if powertrain_ratios else 0
        ))

    return schemas.CategoryStatsResponse(
        total_vehicles=total_vehicles,
        by_power_type=by_power_type,
        by_category=category_results,
        overall_avg_battery_ratio=overall_avg_battery_ratio,
        overall_avg_intelligent_ratio=overall_avg_intelligent_ratio
    )


def get_highest_battery_ratio_vehicle(db: Session) -> Optional[schemas.VehicleWithWeight]:
    all_ev_vehicles = db.query(models.Vehicle).filter(
        models.Vehicle.power_type == PowerType.EV
    ).all()

    ev_vehicles = [v for v in all_ev_vehicles if v.weight_component is not None]

    if not ev_vehicles:
        return None

    max_ratio_vehicle = None
    max_ratio = -1

    for v in ev_vehicles:
        if v.curb_weight > 0:
            ratio = v.weight_component.battery_system_weight / v.curb_weight * 100
            if ratio > max_ratio:
                max_ratio = ratio
                max_ratio_vehicle = v

    if max_ratio_vehicle:
        return crud.get_vehicle_with_weight(db, max_ratio_vehicle.id)

    return None
