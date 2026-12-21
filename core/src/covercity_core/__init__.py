"""CoverCity: bao phủ cực đại có ngân sách và bền vững trên mạng đường đô thị."""
from .models import (Candidate, CoverageInstance, Dataset, DemandGrid, RoadNetwork, SolveResult,
                     SolverConfig, ValidationError)

__version__ = "1.0.0"
__all__ = ["Candidate", "CoverageInstance", "Dataset", "DemandGrid", "RoadNetwork", "SolveResult",
           "SolverConfig", "ValidationError"]
