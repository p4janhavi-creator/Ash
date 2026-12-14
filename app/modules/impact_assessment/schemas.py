from __future__ import annotations
from typing import Any,Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator

class Contract(BaseModel): model_config=ConfigDict(extra="forbid")

class ImpactQuantity(Contract):
    value:float|None=Field(default=None,allow_inf_nan=False)
    unit:str
    source:str|None=None
    data_status:Literal["measured","calculated","configured","unavailable"]="unavailable"
    @model_validator(mode="after")
    def trace(self):
        if self.value is not None and (not self.source or self.data_status=="unavailable"): raise ValueError("provided impact values require source and non-unavailable status")
        return self

class EmissionFactor(Contract):
    value:float=Field(ge=0,allow_inf_nan=False)
    unit:str
    geographic_scope:str=Field(min_length=1)
    source:str=Field(min_length=1)
    publication_version:str=Field(min_length=1)
    applicability:str=Field(min_length=1)
    calculation_method:str=Field(min_length=1)

class ImpactRequest(Contract):
    sample_id:str
    system_boundary:Literal["feedstock_receipt_to_recovered_product","pretreatment_through_recovery","configured_process_boundary"]
    excluded_activities:list[str]=Field(default_factory=list)
    freshwater_input_m3:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="m3"))
    process_water_m3:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="m3"))
    recovered_water_m3:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="m3"))
    energy_kwh:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="kWh"))
    feedstock_kg:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="kg"))
    recovered_product_kg:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="kg"))
    solid_waste_kg:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="kg"))
    wastewater_m3:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="m3"))
    electricity_emission_factor:EmissionFactor|None=None
    thermal_energy_kwh:ImpactQuantity=Field(default_factory=lambda:ImpactQuantity(unit="kWh"))
    thermal_emission_factor:EmissionFactor|None=None
    provenance:dict[str,Any]=Field(default_factory=dict)
    @model_validator(mode="after")
    def validate_units_and_flows(self):
        expected={"freshwater_input_m3":"m3","process_water_m3":"m3","recovered_water_m3":"m3","energy_kwh":"kWh","thermal_energy_kwh":"kWh","feedstock_kg":"kg","recovered_product_kg":"kg","solid_waste_kg":"kg","wastewater_m3":"m3"}
        for name,unit in expected.items():
            if getattr(self,name).unit!=unit: raise ValueError(f"{name} must use {unit}")
        for factor in (self.electricity_emission_factor,self.thermal_emission_factor):
            if factor and factor.unit!="kg CO2e/kWh": raise ValueError("energy emission factors must use kg CO2e/kWh")
        if self.process_water_m3.value is not None and self.recovered_water_m3.value is not None and self.recovered_water_m3.value>self.process_water_m3.value:
            raise ValueError("recovered water cannot exceed configured process water demand")
        return self

class ImpactResult(Contract):
    data_type:Literal["impact_assessment"]="impact_assessment"
    sample_id:str
    status:Literal["calculated_with_configured_data","partial"]
    system_boundary:str
    excluded_activities:list[str]
    indicators:list[dict[str,Any]]
    limitations:list[str]
    provenance:dict[str,Any]
    model_version:str="impact-assessment-0.1"

class ImpactAssessmentService:
    def assess(self,request:ImpactRequest|dict[str,Any])->ImpactResult:
        r=request if isinstance(request,ImpactRequest) else ImpactRequest.model_validate(request)
        q=lambda n:getattr(r,n)
        indicators=[]
        def indicator(name,value,unit,method,sources,assumptions=(),limitation=None):
            indicators.append({"name":name,"value":value,"status":"calculated" if value is not None else "unavailable","unit":unit,
                "calculation_method":method,"source_inputs":sources,"assumptions":list(assumptions),"system_boundary":r.system_boundary,
                "data_completeness":"complete_for_calculation" if value is not None else "incomplete","limitations":limitation or []})
        fresh,water,recovered=q("freshwater_input_m3"),q("process_water_m3"),q("recovered_water_m3")
        indicator("freshwater_consumption",fresh.value,"m3","reported freshwater input",[fresh.source] if fresh.source else [],limitation=[] if fresh.value is not None else ["Freshwater input unavailable."])
        indicator("total_process_water_demand",water.value,"m3","reported process water demand",[water.source] if water.source else [],limitation=[] if water.value is not None else ["Process water demand unavailable."])
        reuse=(recovered.value/water.value if recovered.value is not None and water.value and water.value>0 else None)
        indicator("water_reuse_ratio",reuse,"fraction","recovered_water_m3 / process_water_m3",[x.source for x in (recovered,water) if x.source],limitation=[] if reuse is not None else ["Requires available positive process-water demand and recovered-water flow."])
        energy,product=q("energy_kwh"),q("recovered_product_kg")
        intensity=energy.value/product.value if energy.value is not None and product.value and product.value>0 else None
        indicator("energy_intensity",intensity,"kWh/kg","energy_kwh / recovered_product_kg",[x.source for x in (energy,product) if x.source],limitation=[] if intensity is not None else ["Requires energy and positive recovered product mass."])
        feed=q("feedstock_kg"); util=product.value/feed.value if product.value is not None and feed.value and feed.value>0 else None
        indicator("feedstock_utilisation",util,"kg/kg","recovered_product_kg / feedstock_kg",[x.source for x in (product,feed) if x.source],limitation=[] if util is not None else ["Requires product and positive feedstock mass."])
        waste=q("solid_waste_kg"); wastewater=q("wastewater_m3")
        for name,item,unit in (("solid_waste_generation",waste,"kg"),("wastewater_generation",wastewater,"m3")):
            indicator(name,item.value,unit,"reported process output flow",[item.source] if item.source else [],limitation=[] if item.value is not None else ["Stream measurement/configuration unavailable."])
        factors=(("electricity_ghg_emissions",energy,r.electricity_emission_factor),("thermal_energy_ghg_emissions",q("thermal_energy_kwh"),r.thermal_emission_factor))
        for name,amount,factor in factors:
            value=amount.value*factor.value if amount.value is not None and factor is not None else None
            sources=[amount.source] if amount.source else []
            if factor: sources.append(factor.source)
            unit="kg CO2e"
            indicator(name,value,unit,"energy input × configured emission factor",sources,
                      assumptions=[f"Factor scope: {factor.geographic_scope}; version: {factor.publication_version}; applicability: {factor.applicability}; method: {factor.calculation_method}"] if factor else [],
                      limitation=[] if value is not None else ["No compatible sourced emission factor and energy input were supplied."])
        complete=any(i["value"] is not None for i in indicators)
        return ImpactResult(sample_id=r.sample_id,status="calculated_with_configured_data" if complete else "partial",
            system_boundary=r.system_boundary,excluded_activities=r.excluded_activities,indicators=indicators,
            limitations=["This is a configured engineering indicator assessment, not a certified life-cycle assessment.","Avoided disposal and comparative benefits require an explicit reference baseline and are not inferred."],provenance=r.provenance)
