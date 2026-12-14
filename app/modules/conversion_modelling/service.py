"""Pure gypsum stoichiometry; process performance remains unmodelled."""
from __future__ import annotations

from typing import Any
from .schemas import ConversionRequest, ConversionResult, EnergyBalanceResult, MaterialBalanceResult, Quantity, StoichiometricResult

# Standard atomic weights used as constants, g mol-1. Source: IUPAC CIAAW.
ATOMIC_MASS = {"Ca": 40.078, "S": 32.06, "O": 15.999, "H": 1.008}
SOURCE = "IUPAC Commission on Isotopic Abundances and Atomic Weights, standard atomic weights: https://iupac.org/what-we-do/periodic-table-of-elements/"
MOLAR = {
    "CaSO4·2H2O": ATOMIC_MASS["Ca"] + ATOMIC_MASS["S"] + 4 * ATOMIC_MASS["O"] + 2 * (2 * ATOMIC_MASS["H"] + ATOMIC_MASS["O"]),
    "CaSO4·0.5H2O": ATOMIC_MASS["Ca"] + ATOMIC_MASS["S"] + 4 * ATOMIC_MASS["O"] + .5 * (2 * ATOMIC_MASS["H"] + ATOMIC_MASS["O"]),
    "1.5H2O": 1.5 * (2 * ATOMIC_MASS["H"] + ATOMIC_MASS["O"]),
}
YIELD = MOLAR["CaSO4·0.5H2O"] / MOLAR["CaSO4·2H2O"]


def _quantity(value: Quantity | dict[str, Any], unit: str) -> Quantity:
    if isinstance(value, Quantity):
        q = value
    elif value is None:
        q = Quantity(unit=unit)
    else:
        q = Quantity.model_validate(value)
    if q.unit != unit and q.value is not None:
        raise ValueError(f"expected {unit}, got {q.unit}")
    return q


class ConversionModellingService:
    def model(self, request: ConversionRequest | dict[str, Any]) -> ConversionResult:
        req = request if isinstance(request, ConversionRequest) else ConversionRequest.model_validate(request)
        mass = req.feed_mass_kg.value
        frac = req.gypsum_mass_fraction.value
        if frac is not None and not 0 <= frac <= 1:
            raise ValueError("gypsum_mass_fraction must be between 0 and 1")
        gypsum_mass = mass * frac if mass is not None and frac is not None else None
        product = gypsum_mass * YIELD if gypsum_mass is not None else None
        water = gypsum_mass * MOLAR["1.5H2O"] / MOLAR["CaSO4·2H2O"] if gypsum_mass is not None else None
        closure = MOLAR["CaSO4·2H2O"] - MOLAR["CaSO4·0.5H2O"] - MOLAR["1.5H2O"]
        missing = [name for name, q in (("feed_mass_kg", req.feed_mass_kg), ("gypsum_mass_fraction", req.gypsum_mass_fraction)) if q.value is None]
        stoich = StoichiometricResult(reaction="CaSO4·2H2O → CaSO4·0.5H2O + 1.5H2O",
            basis="Theoretical complete dehydration of the independently specified pure gypsum fraction.", molar_masses_g_mol=MOLAR,
            feed_gypsum_kg=gypsum_mass, theoretical_hemihydrate_kg=product, theoretical_released_water_kg=water,
            theoretical_mass_yield=YIELD, mass_closure_error_g_mol=closure,
            status="calculated" if gypsum_mass is not None else "insufficient_data", source=SOURCE,
            limitations=["Pure-phase theoretical stoichiometry; not experimental conversion or process yield.", "Stoichiometry does not distinguish α- from β-hemihydrate polymorphs.", "No actual product purity, morphology, particle size or residual phase is predicted."])
        return ConversionResult(sample_id=req.sample_id,
            status="stoichiometry_calculated_process_not_modelled" if gypsum_mass is not None else "insufficient_data",
            stoichiometry=stoich, product_quality={"status": "unavailable_no_validated_quality_model", "requirements": req.product_quality_requirements},
            missing_inputs=missing, assumptions=["Gypsum mass fraction is independently supplied when used.", "Stoichiometry assumes complete reaction of the pure gypsum portion."],
            input_provenance=req.input_provenance)

    def material_balance(self, sample_id: str, *, feed_mass_kg: Quantity, gypsum_mass_fraction: Quantity,
                         measured_output_mass_kg: Quantity | None = None, total_input_mass_kg: Quantity | None = None,
                         total_output_mass_kg: Quantity | None = None, input_provenance: dict[str, Any] | None = None) -> MaterialBalanceResult:
        req = ConversionRequest(sample_id=sample_id, feed_mass_kg=feed_mass_kg, gypsum_mass_fraction=gypsum_mass_fraction)
        result = self.model(req).stoichiometry
        feed, fraction = feed_mass_kg.value, gypsum_mass_fraction.value
        non_gypsum = feed * (1-fraction) if feed is not None and fraction is not None else None
        out = measured_output_mass_kg.value if measured_output_mass_kg else None
        total_in = total_input_mass_kg.value if total_input_mass_kg else None
        total_out = total_output_mass_kg.value if total_output_mass_kg else None
        missing = []
        if feed is None: missing.append("feed_mass")
        if fraction is None: missing.append("gypsum_mass_fraction")
        if total_in is None: missing.append("all_input_streams_total")
        if total_out is None: missing.append("all_output_streams_total")
        closure = total_in - total_out if total_in is not None and total_out is not None else None
        status = "closed" if closure is not None else "incomplete"
        return MaterialBalanceResult(sample_id=sample_id, status=status, feed_mass_kg=feed,
            theoretical_gypsum_mass_kg=result.feed_gypsum_kg, theoretical_non_gypsum_solids_kg=non_gypsum,
            theoretical_hemihydrate_kg=result.theoretical_hemihydrate_kg, theoretical_released_water_kg=result.theoretical_released_water_kg,
            measured_output_mass_kg=out, total_input_mass_kg=total_in, total_output_mass_kg=total_out,
            unaccounted_mass_kg=closure, closure_error_kg=closure,
            missing_streams=missing, input_provenance=input_provenance or {})

    def energy_balance(self, *, mass_kg: Quantity, heat_capacity_kj_kg_k: Quantity,
                       initial_temperature_c: Quantity, final_temperature_c: Quantity,
                       latent_heat_kj_kg: Quantity | None = None, vaporized_mass_kg: Quantity | None = None,
                       provenance: dict[str, Any] | None = None) -> EnergyBalanceResult:
        qs = {"mass_kg": mass_kg, "heat_capacity_kj_kg_k": heat_capacity_kj_kg_k,
              "initial_temperature_c": initial_temperature_c, "final_temperature_c": final_temperature_c}
        missing = [name for name, q in qs.items() if q.value is None]
        sensible = mass_kg.value * heat_capacity_kj_kg_k.value * (final_temperature_c.value-initial_temperature_c.value) if not missing else None
        latent = None
        if latent_heat_kj_kg and vaporized_mass_kg and latent_heat_kj_kg.value is not None and vaporized_mass_kg.value is not None:
            latent = latent_heat_kj_kg.value * vaporized_mass_kg.value
        elif latent_heat_kj_kg or vaporized_mass_kg:
            if latent_heat_kj_kg is None or latent_heat_kj_kg.value is None: missing.append("latent_heat_kj_kg")
            if vaporized_mass_kg is None or vaporized_mass_kg.value is None: missing.append("vaporized_mass_kg")
        total = sensible + (latent or 0) if sensible is not None else None
        return EnergyBalanceResult(status="calculated_from_configured_inputs" if total is not None else "incomplete",
            sensible_heat_kj=sensible, latent_heat_kj=latent, theoretical_heat_kj=total,
            missing_inputs=sorted(set(missing)), input_provenance=provenance or {})
