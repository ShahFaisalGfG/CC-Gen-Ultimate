# registry.py - every task by its config, for the API and the command line that run them
#
# Importing this loads every engine wrapper. What only describes a job (ccgen/core/jobs.py and the
# app's window) imports ccgen.core.tasks.configs instead.

from typing import Annotated, Callable, Union

from pydantic import Field, TypeAdapter

from ccgen.core.tasks.base import Task
from ccgen.core.tasks.configs import (
    DubConfig,
    GenerateConfig,
    SaveVoiceConfig,
    StudioConfig,
    TaskConfigBase,
    TranslateConfig,
    TransliterateConfig,
    VoiceSampleConfig,
    WorkflowConfig,
)
from ccgen.core.tasks.dub import DubTask
from ccgen.core.tasks.generate import GenerateTask
from ccgen.core.tasks.studio import StudioTask
from ccgen.core.tasks.translate import TranslateTask
from ccgen.core.tasks.transliterate import TransliterateTask
from ccgen.core.tasks.voices import SaveVoiceTask, VoiceSampleTask
from ccgen.core.tasks.workflow import WorkflowTask

TaskConfig = Annotated[
    Union[
        GenerateConfig, TranslateConfig, TransliterateConfig, DubConfig, WorkflowConfig, StudioConfig, SaveVoiceConfig,
        VoiceSampleConfig,
    ],
    Field(discriminator="task"),
]
# Validates a JSON request body into the matching config dataclass; used by the API and the CLI.
TASK_CONFIG = TypeAdapter(TaskConfig)

_TASKS: dict[type, Callable[..., Task]] = {
    GenerateConfig: GenerateTask,
    TranslateConfig: TranslateTask,
    TransliterateConfig: TransliterateTask,
    DubConfig: DubTask,
    WorkflowConfig: WorkflowTask,
    StudioConfig: StudioTask,
    SaveVoiceConfig: SaveVoiceTask,
    VoiceSampleConfig: VoiceSampleTask,
}


def create_task(config: TaskConfigBase) -> Task:
    """Instantiate the task that runs `config`."""
    factory = _TASKS.get(type(config))
    if factory is None:
        raise ValueError(f"No task runs {type(config).__name__}.")
    return factory(config)
