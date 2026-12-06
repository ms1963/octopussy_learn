from typing import List, Any
from octopussy.workflows.base import BaseWorkflow
from octopussy.agents.base import BaseAgent

class PipelineWorkflow(BaseWorkflow):
    """
    POSA Pipes and Filters Pattern:
    Executes agents sequentially, where output of stage i becomes input to stage i+1.
    """
    def __init__(self, name: str, stages: List[BaseAgent], subagent_limit: int = 8):
        super().__init__(name, subagent_limit)
        if len(stages) > self.subagent_limit:
            raise ValueError(f"Workflow exceeds subagent limit of {self.subagent_limit}")
        self.stages = stages

    def execute(self, initial_input: str) -> str:
        current_data = initial_input
        for idx, stage in enumerate(self.stages):
            stage.notify("PIPELINE_STAGE", f"Pipeline '{self.name}' executing stage {idx + 1}/{len(self.stages)}")
            current_data = stage.run(current_data)
        return current_data
