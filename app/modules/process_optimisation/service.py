"""Deterministic grid search over explicitly sourced user bounds."""
from __future__ import annotations
import itertools, math
from .schemas import OptimisationRequest, OptimisationResult

class ProcessOptimisationService:
    def run(self, request: OptimisationRequest | dict) -> OptimisationResult:
        req = request if isinstance(request, OptimisationRequest) else OptimisationRequest.model_validate(request)
        enabled, disabled = [], []
        model_objectives = (req.validated_model or {}).get("objectives", {})
        for obj in req.objectives:
            if obj.name in {"maximise_conversion", "maximise_quality"}:
                spec = model_objectives.get(obj.name, {})
                if (req.mode != "prediction_based" or not self._valid_model(req.validated_model)
                        or not spec.get("validation_evidence") or spec.get("unit") != obj.unit
                        or not set(spec.get("coefficient_by_variable", {})).issubset({v.name for v in req.variables})):
                    disabled.append(obj.name)
                    continue
            enabled.append(obj)
        if not req.variables or not enabled or (req.mode == "prediction_based" and disabled):
            status = "prediction_objectives_disabled" if disabled else "not_optimised_insufficient_configuration"
            return OptimisationResult(sample_id=req.sample_id, status=status, candidates=[], pareto_front=[], sensitivity={},
                search_completeness={"evaluated": 0, "total": 0, "complete": False}, disabled_objectives=disabled,
                model_limitations=["No default operating ranges, objective coefficients or validated conversion model are supplied."], input_provenance=req.input_provenance)
        if any(v.name in c.variable and v.unit != c.unit for v in req.variables for c in req.constraints):
            raise ValueError("constraint units must match the associated variable")
        axes=[]
        for v in req.variables:
            if v.fixed: axes.append([v.fixed_value]); continue
            count=math.floor((v.maximum-v.minimum)/v.step+1e-10)
            vals=[v.minimum+i*v.step for i in range(count+1)]
            if vals[-1] < v.maximum-1e-10: vals.append(v.maximum)
            axes.append(vals)
        total=math.prod(map(len,axes)); points=list(itertools.islice(itertools.product(*axes), req.maximum_evaluations))
        candidates=[]
        for point in points:
            condition={v.name:x for v,x in zip(req.variables,point)}
            violations=[]
            for c in req.constraints:
                x=condition[c.variable]
                if (c.operator=="<=" and x>c.value) or (c.operator==">=" and x<c.value) or (c.operator=="==" and not math.isclose(x,c.value)):
                    violations.append({"constraint":c.name,"value":x,"required":f"{c.operator} {c.value}","source":c.source,"validation_status":c.validation_status})
            values={}
            for o in enabled:
                spec = model_objectives.get(o.name, {}) if o.name in {"maximise_conversion", "maximise_quality"} else o.model_dump()
                values[o.name] = spec.get("constant", 0)+sum(spec.get("coefficient_by_variable",{}).get(name,0)*x for name,x in condition.items())
            candidates.append({"conditions":condition,"feasible":not violations,"constraint_violations":violations,
                "objective_values":{o.name:{"value":values[o.name],"unit":o.unit} for o in enabled}})
        feasible=[(i,c) for i,c in enumerate(candidates) if c["feasible"]]
        def vec(c): return [c["objective_values"][o.name]["value"]*(1 if o.direction=="minimise" else -1) for o in enabled]
        front=[]
        for i,c in feasible:
            a=vec(c)
            dominated=any(all(x<=y for x,y in zip(vec(d),a)) and any(x<y for x,y in zip(vec(d),a)) for j,d in feasible if i!=j)
            if not dominated: front.append(i)
        sensitivity={v.name:{o.name:{"minimum":min(c["objective_values"][o.name]["value"] for c in candidates),"maximum":max(c["objective_values"][o.name]["value"] for c in candidates),"interpretation":"grid sensitivity range; not statistical uncertainty"} for o in enabled} for v in req.variables}
        truncated=total>len(points)
        return OptimisationResult(sample_id=req.sample_id,status="search_truncated" if truncated else "optimised",candidates=candidates,
            pareto_front=front,sensitivity=sensitivity,search_completeness={"evaluated":len(points),"total":total,"complete":not truncated},
            disabled_objectives=disabled,model_limitations=["Objectives are transparent linear user-configured expressions, not empirical conversion predictions.","A feasible candidate only satisfies supplied constraints; absent safety/equipment limits are not inferred."], input_provenance=req.input_provenance)

    @staticmethod
    def _valid_model(model):
        return bool(model and model.get("validated") is True and model.get("version") and model.get("scope") and model.get("validation_evidence") and model.get("model_type") == "linear_objective_equations")
