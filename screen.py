import asyncio
import uuid
from urllib.parse import unquote, urlparse

from dbus_next.aio import MessageBus
from dbus_next import Variant, Message, MessageType

PORTAL_BUS = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"


async def take_screenshot(interactive: bool = False) -> str:
    """Take a screenshot via the XDG Desktop Portal (Wayland-safe). Returns a local file path."""
    bus = await MessageBus().connect()

    token = f"screenshot{uuid.uuid4().hex}"
    options = {
        "handle_token": Variant("s", token),
        "interactive": Variant("b", interactive),
    }

    unique_name = bus.unique_name.lstrip(":").replace(".", "_")
    expected_path = f"/org/freedesktop/portal/desktop/request/{unique_name}/{token}"

    result_future: asyncio.Future = asyncio.get_event_loop().create_future()

    def message_handler(message: Message):
        if (
            message.message_type == MessageType.SIGNAL
            and message.interface == "org.freedesktop.portal.Request"
            and message.member == "Response"
            and message.path == expected_path
        ):
            if not result_future.done():
                result_future.set_result(message.body)
            return True
        return False

    bus.add_message_handler(message_handler)

    # Subscribe to the signal explicitly via AddMatch
    add_match = Message(
        destination="org.freedesktop.DBus",
        path="/org/freedesktop/DBus",
        interface="org.freedesktop.DBus",
        member="AddMatch",
        signature="s",
        body=[f"type='signal',interface='org.freedesktop.portal.Request',path='{expected_path}'"],
    )
    await bus.call(add_match)

    call_msg = Message(
        destination=PORTAL_BUS,
        path=PORTAL_PATH,
        interface="org.freedesktop.portal.Screenshot",
        member="Screenshot",
        signature="sa{sv}",
        body=["", options],
    )
    reply = await bus.call(call_msg)
    if reply.message_type == MessageType.ERROR:
        raise RuntimeError(f"Screenshot call failed: {reply.body}")

    response_code, results = await asyncio.wait_for(result_future, timeout=30)
    if response_code != 0:
        raise RuntimeError(f"Screenshot request denied or cancelled (code {response_code})")

    uri = results["uri"].value
    parsed = urlparse(uri)
    path = unquote(parsed.path)
    return path


if __name__ == "__main__":
    path = asyncio.run(take_screenshot())
    print(f"Screenshot saved to: {path}")
