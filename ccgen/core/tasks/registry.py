# registry.py - every task by its config, for the API and the command line that run them
#
# Importing this loads every engine wrapper. What only describes a job (ccgen/core/jobs.py and the
# app's window) imports ccgen.core.tasks.configs instead.

from typing import Callable

from ccgen.core.tasks.base import Task
from ccgen.core.tasks.configs import (
    CheckConsentConfig,
    CheckReadingConfig,
    DubConfig,
    GenerateConfig,
    SaveVoiceConfig,
    SpeakConfig,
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
from ccgen.core.tasks.voices import CheckConsentTask, CheckReadingTask, SaveVoiceTask, SpeakTask, VoiceSampleTask
from ccgen.core.tasks.workflow import WorkflowTask

_TASKS: dict[type, Callable[..., Task]] = {
    GenerateConfig: GenerateTask,
    TranslateConfig: TranslateTask,
    TransliterateConfig: TransliterateTask,
    DubConfig: DubTask,
    WorkflowConfig: WorkflowTask,
    StudioConfig: StudioTask,
    SaveVoiceConfig: SaveVoiceTask,
    CheckReadingConfig: CheckReadingTask,
    CheckConsentConfig: CheckConsentTask,
    SpeakConfig: SpeakTask,
    VoiceSampleConfig: VoiceSampleTask,
}


def create_task(config: TaskConfigBase) -> Task:
    """Instantiate the task that runs `config`."""
    factory = _TASKS.get(type(config))
    if factory is None:
        raise ValueError(f"No task runs {type(config).__name__}.")
    return factory(config)
