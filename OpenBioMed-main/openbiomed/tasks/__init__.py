from typing import Optional

from openbiomed.tasks.multi_modal_tasks.text_based_molecule_editing import TextMoleculeEditing
from openbiomed.tasks.multi_modal_tasks.molecule_text_translation import MoleculeCaptioning
from openbiomed.tasks.multi_modal_tasks.text_guided_molecule_generation import TextGuidedMoleculeGeneration
from openbiomed.tasks.multi_modal_tasks.molecule_question_answering import MoleculeQA
from openbiomed.tasks.multi_modal_tasks.protein_text_translation import TextBasedProteinGeneration
from openbiomed.tasks.multi_modal_tasks.protein_question_answering import ProteinQA
from openbiomed.tasks.multi_modal_tasks.mutation_text_translation import MutationExplanation, MutationEngineering
from openbiomed.tasks.aidd_tasks.molecule_property_prediction import MoleculePropertyPrediction, MoleculePropertyPredictionRegression
from openbiomed.tasks.aidd_tasks.protein_molecule_docking import PocketMoleculeDocking
from openbiomed.tasks.aidd_tasks.structure_based_drug_design import StructureBasedDrugDesign
from openbiomed.tasks.aidd_tasks.protein_folding import ProteinFolding
from openbiomed.tasks.aidd_tasks.cell_annotation import CellAnnotation

TASK_REGISTRY = {
    "text_based_molecule_editing": TextMoleculeEditing,
    "molecule_captioning": MoleculeCaptioning,
    "text_guided_molecule_generation": TextGuidedMoleculeGeneration,
    "molecule_question_answering": MoleculeQA,
    "protein_question_answering": ProteinQA,
    "text_based_protein_generation": TextBasedProteinGeneration,
    "molecule_property_prediction": MoleculePropertyPrediction,
    "molecule_property_prediction_regression": MoleculePropertyPredictionRegression,
    "pocket_molecule_docking": PocketMoleculeDocking,
    "structure_based_drug_design": StructureBasedDrugDesign,
    "mutation_explanation": MutationExplanation,
    "mutation_engineering": MutationEngineering,
    "protein_folding": ProteinFolding,
    "cell_annotation": CellAnnotation,
}

def check_compatible(task_name: str, dataset_name: Optional[str], model_name: Optional[str]) -> None:
    # Check if the dataset and model supports the task
    # If not, raise NotImplementedError
    pass