class EngineeringCalculation:
    @staticmethod
    def record(name, inputs, equations, assumptions, result, units, sources, independent_check):
        if not equations or not assumptions or not units or not independent_check:
            raise ValueError("Equations, assumptions, units and independent check are mandatory.")
        return {"name": name, "inputs": inputs, "equations": equations, "assumptions": assumptions,
                "result": result, "units": units, "sources": sources,
                "independent_check": independent_check, "status": "requires_engineer_review"}
