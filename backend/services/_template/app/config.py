"""Service settings. Copy this file into a new service and set the service name."""

from kosh_common.settings import KoshSettings


class Settings(KoshSettings):
    service_name: str = "template-service"
