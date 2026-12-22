"""The Asterisk Call Status integration."""
from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.const import CONF_PORT, CONF_USERNAME, CONF_PASSWORD
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, RECONNECT_SECONDS, UPDATE_SECONDS
from .models import AsteriskCallStatusData
from .helpers import AsteriskCallStatusHelper

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.CAMERA]
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Asterisk Call Status from a config entry."""
    address: str = entry.data[CONF_HOST]
    port: int = entry.data[CONF_PORT]
    username: str = entry.data[CONF_USERNAME]
    password: str = entry.data[CONF_PASSWORD]
    # dbname: str = entry.data[CONF_DBNAME]

    asterisk_helper = AsteriskCallStatusHelper(
        address,
        port,
        username,
        password)

    async def _async_update():
        """Reconnect if needed, the state itself is pushed by Asterisk."""
        if not asterisk_helper.isconnected:
            try:
                await hass.async_add_executor_job(asterisk_helper.connect)
            except OSError as ex:
                coordinator.update_interval = timedelta(seconds=RECONNECT_SECONDS)
                raise UpdateFailed(
                    f"Unable to communicate with the Asterisk AMI: {ex}"
                ) from ex
            coordinator.update_interval = timedelta(seconds=UPDATE_SECONDS)
        return asterisk_helper.isconnected

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name=DOMAIN,
        update_method=_async_update,
        update_interval=timedelta(seconds=UPDATE_SECONDS),
    )

    # Raises ConfigEntryNotReady on failure, Home Assistant then retries later
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = AsteriskCallStatusData(
        entry.title, asterisk_helper, coordinator
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    async def _async_stop(event: Event) -> None:
        """Close the connection."""
        await hass.async_add_executor_job(asterisk_helper.disconnect)

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop)
    )
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update."""
    _LOGGER.debug("_async_update_listener")
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    _LOGGER.debug("async_unload_entry")
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    data = hass.data[DOMAIN].pop(entry.entry_id)
    await hass.async_add_executor_job(data.device.disconnect)
    return True
