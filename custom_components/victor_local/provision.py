"""The victor_local.provision action: change a trap's Wi-Fi without the app.

How it is used: put the trap in setup mode (on fw 2.0.17, hold the Wi-Fi
button until the blue LED flashes; it works at any time, not only while
inserting the batteries), connect Home Assistant's Wi-Fi (wlan0) to the trap's
VICTOR-XXXXXX network under Settings > System > Network, run this action, then
disconnect wlan0 again. The trap switches off its setup network (wlan0 turns
red) and reboots onto the new Wi-Fi.

The trap's setup endpoint answers on http://192.168.1.1/ (observed: 204 No
Content). It can also drop the connection while rebooting, so an empty reply
counts as success. GET / never answers, and there is no known way to read the
current settings back. After the change the trap often does not report until
its next scheduled check-in, so a missing report right away is not a failure.
The trap only accepts a bare host name ending in .victorsmartkill.com; it adds
https:// itself and refuses IP addresses.
"""
from __future__ import annotations

import ipaddress
import logging

import aiohttp
import voluptuous as vol

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service

from .const import (
    ATTR_AP_ADDRESS,
    ATTR_PASSWORD,
    ATTR_SSID,
    ATTR_TRAP_HOST,
    DEFAULT_AP_ADDRESS,
    DEFAULT_TRAP_HOST,
    DOMAIN,
    SERVICE_PROVISION,
    SERVICE_SHOW_TOKENS,
    TRAP_HOST_SUFFIX,
)
from .tokens import async_show_tokens

_LOGGER = logging.getLogger(__name__)

PROVISION_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_SSID): cv.string,
        vol.Required(ATTR_PASSWORD): cv.string,
        vol.Optional(ATTR_TRAP_HOST, default=DEFAULT_TRAP_HOST): cv.string,
        vol.Optional(ATTR_AP_ADDRESS, default=DEFAULT_AP_ADDRESS): cv.string,
    }
)

SCAN_TIMEOUT = aiohttp.ClientTimeout(total=10)
SEND_TIMEOUT = aiohttp.ClientTimeout(total=15)


def async_register_services(hass: HomeAssistant) -> None:
    """Register the provision action once for the integration.

    Admin only: it sends the Wi-Fi password to the trap's setup address.
    """
    if not hass.services.has_service(DOMAIN, SERVICE_SHOW_TOKENS):

        async def _show_tokens(call: ServiceCall) -> ServiceResponse:
            return async_show_tokens(hass)

        # Admin only: returns every trap's token so it can be kept safe.
        async_register_admin_service(
            hass,
            DOMAIN,
            SERVICE_SHOW_TOKENS,
            _show_tokens,
            schema=vol.Schema({}),
            supports_response=SupportsResponse.ONLY,
        )

    if hass.services.has_service(DOMAIN, SERVICE_PROVISION):
        return

    async def _provision(call: ServiceCall) -> ServiceResponse:
        return await async_provision(hass, call)

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_PROVISION,
        _provision,
        schema=PROVISION_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )


def _check_ap_address(value: str) -> str:
    """The trap's setup address: a private IPv4 address, nothing else."""
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        address = None
    if address is None or address.version != 4 or not address.is_private:
        raise ServiceValidationError(
            f"ap_address must be the trap's private IPv4 setup address, "
            f"normally {DEFAULT_AP_ADDRESS}. Got: {value}"
        )
    return str(address)


def _check_trap_host(value: str) -> str:
    host = value.strip().lower()
    if "://" in host or "/" in host or not host.endswith(TRAP_HOST_SUFFIX):
        raise ServiceValidationError(
            f"trap_host must be a bare host name ending in {TRAP_HOST_SUFFIX}, "
            f"for example {DEFAULT_TRAP_HOST} (no https://, no IP address). "
            f"Got: {value}"
        )
    return host


async def async_provision(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    ssid: str = call.data[ATTR_SSID]
    password: str = call.data[ATTR_PASSWORD]
    trap_host = _check_trap_host(call.data[ATTR_TRAP_HOST])
    address = _check_ap_address(call.data[ATTR_AP_ADDRESS])
    session = async_get_clientsession(hass)

    # 1. Is the trap there at all? Its scan also tells us whether it can see
    #    the network it is about to join.
    try:
        async with session.get(
            f"http://{address}/wifiscan", timeout=SCAN_TIMEOUT
        ) as resp:
            scan = await resp.text()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(
            f"Could not reach the trap at {address}. Put the trap in setup mode "
            "and connect Home Assistant's Wi-Fi (wlan0) to its VICTOR-XXXXXX "
            f"network first. ({err})"
        ) from err
    ssid_seen = ssid in scan

    # 2. Send the settings. The trap usually drops the connection while it
    #    reboots; that is the expected outcome, not an error.
    payload = {"ssid": ssid, "password": password, "trap_host": trap_host}
    reply = "ok"
    try:
        async with session.post(
            f"http://{address}/", json=payload, timeout=SEND_TIMEOUT
        ) as resp:
            await resp.read()
            reply = f"http {resp.status}"
    except (aiohttp.ServerDisconnectedError, aiohttp.ClientPayloadError):
        reply = "empty reply (trap is rebooting)"
    except TimeoutError:
        reply = "no reply (trap is probably rebooting)"
    except aiohttp.ClientError as err:
        raise HomeAssistantError(
            f"The trap at {address} answered the scan but the settings could "
            f"not be sent: {err}"
        ) from err

    _LOGGER.info(
        "Sent Wi-Fi settings to the trap at %s: ssid=%s, trap_host=%s, reply: %s",
        address,
        ssid,
        trap_host,
        reply,
    )
    if not ssid_seen:
        _LOGGER.warning(
            "The trap's Wi-Fi scan did not list %s. Check the spelling, and that "
            "it is a 2.4 GHz network within range of the trap.",
            ssid,
        )
    return {
        "sent": True,
        "reply": reply,
        "ssid": ssid,
        "ssid_seen_by_trap": ssid_seen,
        "trap_host": trap_host,
        "next_step": "The trap accepted the settings and reboots onto the new "
        "Wi-Fi. Disconnect wlan0 and turn off auto-connect to the trap's "
        "network. The first report can wait until the trap's next scheduled "
        "check-in (up to about a day). Retry if it never reports.",
    }
