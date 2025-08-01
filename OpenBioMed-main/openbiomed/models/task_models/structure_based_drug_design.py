from abc import ABC, abstractmethod
from typing import Any, Dict, List, Union

import torch

from openbiomed.data import Molecule, Pocket
from openbiomed.models.base_model import BaseModel
from openbiomed.utils.collator import EnsembleCollator
from openbiomed.utils.config import Config
from openbiomed.utils.featurizer import EnsembleFeaturizer, Featurized
from openbiomed.utils.misc import sub_dict

class StructureBasedDrugDesignModel(BaseModel, ABC):
    def __init__(self, model_cfg: Config) -> None:
        super().__init__(model_cfg)

    def _add_task(self) -> None:
        self.supported_tasks["structure_based_drug_design"] = {
            "forward_fn": self.forward_structure_based_drug_design,
            "predict_fn": self.predict_structure_based_drug_design,
            "featurizer": EnsembleFeaturizer({
                **sub_dict(self.featurizers, ["pocket"]),
                "label": self.featurizers["molecule"]
            }),
            "collator": EnsembleCollator({
                **sub_dict(self.collators, ["pocket"]),
                "label": self.collators["molecule"]
            })
        }
    
    @abstractmethod
    def forward_structure_based_drug_design(self, 
        pocket: Featurized[Pocket], 
        label: Featurized[Molecule],
    ) -> Dict[str, torch.Tensor]:
        raise NotImplementedError

    @abstractmethod
    @torch.no_grad()
    def predict_structure_based_drug_design(self,
        pocket: Featurized[Pocket], 
    ) -> List[Molecule]:
        raise NotImplementedError