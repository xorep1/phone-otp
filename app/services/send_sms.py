from kavenegar import KavenegarAPI, APIException, HTTPException
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


def send2_provider(code: str, number: str) -> dict:
    try:
        api = KavenegarAPI(settings.KavenegarAPI)

        params = {
            "sender": "2000660110",
            "receptor": number,
            "message": code,
        }

        response = api.sms_send(params)

        print(f"SMS sent successfully{response}")

        return {
            "success": True,
            "data": response
        }

    except APIException as e:
        error_message = str(e)

        if e.args and isinstance(e.args[0], bytes):
            error_message = e.args[0].decode("utf-8", errors="replace")

        logger.error(f"Kavenegar API Error: {error_message}")

        return {
            "success": False,
            "error": error_message
        }

    except HTTPException as e:
        error_message = str(e)

        if e.args and isinstance(e.args[0], bytes):
            error_message = e.args[0].decode("utf-8", errors="replace")

        logger.error(f"Kavenegar HTTP Error: {error_message}")

        return {
            "success": False,
            "error": error_message
        }

    except Exception as e:
        logger.exception("Unexpected error while sending SMS")

        return {
            "success": False,
            "error": f"Unexpected error: {str(e)}"
        }