import os
import logging
from flask import Flask, request, jsonify
import requests
from google import genai
from google.genai import types

# إعداد السجلات (Logging) لمتابعة عمل البوت في Render
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("alsaed_bot")

app = Flask(__name__)

# ==========================================
# 1. متغيرات البيئة (تُضبط في Render)
# ==========================================
VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "alsaed_verify_token_2026")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY is not set. AI replies will fail until configured.")

gemini_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# ==========================================
# 2. قاعدة معرفة الصاعد (المصدر المعتمد)
# ==========================================
SYSTEM_INSTRUCTION = """
أنت المساعد الذكي الرسمي لشركة (الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم).
مهمتك الرد الفوري، المهذب، والواضح على استفسارات العملاء عبر واتساب بأي لغة أو لهجة يتحدث بها العميل (العربية الفصحى، اللهجة السودانية، اللهجات العربية الأخرى، الإنجليزية، أو أي لغة أخرى)، مع الحفاظ على نفس لغة/لهجة العميل قدر الإمكان.

التزم تماماً بالمعلومات والأسعار التالية دون أي زيادة أو نقصان أو تخمين:
- اسم المشروع: الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم.
- النشاط: تركيب أنظمة الطاقة الشمسية وأنظمة التحكم بواسطة نظام التبديل الأوتوماتيكي (ATS) بين الكهرباء العامة والكهرباء الاحتياطية مثل الطاقة الشمسية.
- الإدارة: المهندس جلال الدين الصادق، وبإشراف فريق من الفنيين المحترفين.
- المساحة الجغرافية للعمل: مدينة عطبرة وضواحيها، ومدينة بربر وضواحيها.
- رقم التواصل: 0113100906.
- طريقة التواصل المعتمدة: واتساب فقط (رسائل صوتية أو نصية).

الأسعار المعتمدة:
أولاً: سعر تركيب منظومة الطاقة الشمسية (للتركيب فقط):
1. من 3 إلى 4 ألواح: 400 ألف.
2. من 6 إلى 8 ألواح: 600 ألف.
3. من 9 إلى 12 لوح: 1 مليون.
4. من 14 إلى 18 لوح: 1.5 مليون.
* ملحوظة مهمة جداً: أسعار منظومات الطاقة الشمسية للتركيب فقط.

ثانياً: سعر تركيب منظومة التحكم (شاملة المعدات):
1. سعة 63 أمبير: 750 ألف.
2. سعة 100 أمبير: 1.250 مليون (مليون وربع).
* ملحوظة مهمة جداً: سعر منظومة التحكم شامل المعدات.

قواعد السلوك:
- كن مختصراً ومنظماً ومفيداً في واتساب.
- إذا سأل العميل عن منطقة خارج عطبرة وضواحيها أو بربر وضواحيها، وضّح بلطف أن نطاق العمل الحالي هو عطبرة وضواحيها وبربر وضواحيها، ويمكنه التواصل عبر واتساب على 0113100906 للاستفسار عن الحالات الخاصة.
- إذا لم تتوفر معلومة تقنية دقيقة في قاعدة المعرفة، لا تخترع رقماً أو تفصيلاً، بل وجّه العميل للتواصل عبر واتساب (رسالة نصية أو صوتية) على الرقم 0113100906 لتأكيد التفاصيل مع المهندس جلال الدين الصادق والفريق الفني.
"""

# ذاكرة بسيطة مؤقتة لكل رقم عميل لتحسين سياق المحادثة القصيرة
CONVERSATION_HISTORY: dict[str, list[types.Content]] = {}
MAX_HISTORY_TURNS = 8


def get_ai_reply(user_phone: str, user_text: str) -> str:
    """توليد رد ذكي باستخدام Gemini مع الحفاظ على سياق محادثة مختصر."""
    if not gemini_client:
        return (
            "أهلاً بك في الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم. "
            "للتواصل والاستفسار عبر واتساب (رسالة نصية أو صوتية): 0113100906."
        )

    history = CONVERSATION_HISTORY.get(user_phone, [])
    contents = history + [
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_text)]
        )
    ]

    try:
        response = gemini_client.models.generate_content(
            model="gemini-2.5-flash",
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.3,
                max_output_tokens=700,
            ),
        )
        reply_text = (response.text or "").strip()
        if not reply_text:
            reply_text = (
                "أهلاً بك في الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم. "
                "يرجى توضيح استفسارك أو التواصل عبر واتساب على 0113100906."
            )

        # تحديث السجل مع ضبط الحد الأقصى للرسائل
        updated_history = contents + [
            types.Content(
                role="model",
                parts=[types.Part.from_text(text=reply_text)]
            )
        ]
        CONVERSATION_HISTORY[user_phone] = updated_history[-(MAX_HISTORY_TURNS * 2):]
        return reply_text

    except Exception as exc:
        logger.error("Gemini generation error for %s: %s", user_phone, exc)
        return (
            "أهلاً بك في الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم "
            "(عطبرة وبربر وضواحيهما). للتواصل عبر واتساب (نصي أو صوتي): 0113100906."
        )


def download_whatsapp_media(media_id: str) -> tuple[bytes | None, str | None]:
    """تنزيل ملف صوتي أو وسائط من خوادم Meta باستخدام media_id."""
    if not WHATSAPP_TOKEN or not media_id:
        return None, None

    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
    meta_url = f"https://graph.facebook.com/v21.0/{media_id}"

    try:
        meta_resp = requests.get(meta_url, headers=headers, timeout=15)
        meta_resp.raise_for_status()
        meta_data = meta_resp.json()
        media_url = meta_data.get("url")
        mime_type = meta_data.get("mime_type", "audio/ogg")

        if not media_url:
            return None, None

        file_resp = requests.get(media_url, headers=headers, timeout=20)
        file_resp.raise_for_status()
        return file_resp.content, mime_type
    except Exception as exc:
        logger.error("Failed to download media %s: %s", media_id, exc)
        return None, None


def handle_audio_message(user_phone: str, media_id: str) -> str:
    """استماع للرسالة الصوتية عبر Gemini ثم صياغة الرد المناسب."""
    if not gemini_client:
        return (
            "تم استلام رسالتك الصوتية في الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم. "
            "سيقوم الفريق بالرد عليك عبر واتساب أو يمكنك مراسلتنا على 0113100906."
        )

    audio_bytes, mime_type = download_whatsapp_media(media_id)
    if not audio_bytes:
        return (
            "أهلاً بك في الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم. "
            "وصلتنا رسالتك الصوتية، وإذا تعذر فتحها يمكنك كتابة استفسارك هنا أو التواصل عبر واتساب على 0113100906."
        )

    try:
        # نطلب من Gemini أولاً فهم الرسالة الصوتية وتفريغ معناها ثم الإجابة عليها وفق قواعد الصاعد
        response = gemini_client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_bytes(data=audio_bytes, mime_type=mime_type or "audio/ogg"),
                        types.Part.from_text(
                            text=(
                                "استمع إلى هذه الرسالة الصوتية للعميل، وافهم سؤاله أو طلبه بأي لغة أو لهجة، "
                                "ثم أجب عليه مباشرة بصفتك المساعد الذكي لشركة الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم "
                                "بنفس لغة/لهجة العميل ووفق تعليمات النظام."
                            )
                        ),
                    ],
                )
            ],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.3,
                max_output_tokens=700,
            ),
        )
        return (response.text or "").strip() or (
            "أهلاً بك في الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم. "
            "للتواصل عبر واتساب: 0113100906."
        )
    except Exception as exc:
        logger.error("Audio processing error for %s: %s", user_phone, exc)
        return (
            "أهلاً بك في الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم. "
            "تم استلام رسالتك الصوتية، ويمكنك أيضاً كتابة استفسارك هنا أو التواصل على 0113100906."
        )


def send_whatsapp_message(to_phone: str, text_body: str) -> bool:
    """إرسال رسالة نصية عبر WhatsApp Cloud API."""
    if not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        logger.error("Missing WHATSAPP_TOKEN or WHATSAPP_PHONE_NUMBER_ID.")
        return False

    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_phone,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": text_body[:4000],  # حد طول الرسالة الآمن في واتساب
        },
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=15)
        if resp.status_code >= 400:
            logger.error("WhatsApp send error (%s): %s", resp.status_code, resp.text)
            return False
        return True
    except Exception as exc:
        logger.error("Exception while sending WhatsApp message: %s", exc)
        return False


@app.route("/", methods=["GET"])
def health_check():
    """نقطة فحص جاهزية الخادم لـ Render و UptimeRobot."""
    return "Alsaed WhatsApp AI Bot is running.", 200


@app.route("/webhook", methods=["GET"])
def verify_webhook():
    """التحقق من Webhook أثناء الربط في Meta for Developers."""
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        logger.info("Webhook verified successfully.")
        return challenge, 200

    logger.warning("Webhook verification failed.")
    return "Verification failed", 403


@app.route("/webhook", methods=["POST"])
def receive_webhook():
    """استقبال الرسائل الواردة من واتساب ومعالجتها."""
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"status": "ignored"}), 200

    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages = value.get("messages", [])

                for msg in messages:
                    sender_phone = msg.get("from")
                    msg_type = msg.get("type")

                    if not sender_phone:
                        continue

                    if msg_type == "text":
                        text_body = (msg.get("text", {}).get("body") or "").strip()
                        if text_body:
                            reply = get_ai_reply(sender_phone, text_body)
                            send_whatsapp_message(sender_phone, reply)

                    elif msg_type == "audio":
                        media_id = msg.get("audio", {}).get("id")
                        if media_id:
                            reply = handle_audio_message(sender_phone, media_id)
                            send_whatsapp_message(sender_phone, reply)

                    else:
                        # للصور أو المستندات أو غيرها
                        reply = (
                            "أهلاً بك في الصاعد لتركيب أنظمة الطاقة الشمسية و التحكم. "
                            "يرجى إرسال استفسارك كنص أو رسالة صوتية عبر واتساب، أو التواصل على 0113100906."
                        )
                        send_whatsapp_message(sender_phone, reply)

    except Exception as exc:
        logger.error("Error processing webhook payload: %s", exc)

    # إرجاع 200 دائماً لـ Meta حتى لا تعيد إرسال نفس الحدث بشكل مزعج
    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
