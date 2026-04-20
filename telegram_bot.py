import os
import logging
from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv(os.path.expanduser("~/.env"))
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

anthropic_client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

# 每个用户独立的对话历史 {user_id: [messages]}
conversation_histories: dict[int, list[dict]] = {}

SYSTEM_PROMPT = (
    "你是一个有帮助的 AI 助手，支持中英文双语对话。"
    "请根据用户使用的语言来回复。回答要简洁、准确、友好。"
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "你好！我是 Claude AI 助手 🤖\n\n"
        "直接发消息给我就可以对话。\n"
        "发送 /clear 可以清除对话历史，开始新对话。"
    )


async def clear(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    conversation_histories[user_id] = []
    await update.message.reply_text("✅ 对话历史已清除，我们重新开始吧！")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    user_message = update.message.text

    if user_id not in conversation_histories:
        conversation_histories[user_id] = []

    conversation_histories[user_id].append({"role": "user", "content": user_message})

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    try:
        response = anthropic_client.messages.create(
            model="claude-opus-4-7",
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            messages=conversation_histories[user_id],
        )

        assistant_message = next(
            (block.text for block in response.content if block.type == "text"), ""
        )

        conversation_histories[user_id].append(
            {"role": "assistant", "content": assistant_message}
        )

        # 超过 20 轮时只保留最近 20 轮，避免内存无限增长
        if len(conversation_histories[user_id]) > 40:
            conversation_histories[user_id] = conversation_histories[user_id][-40:]

        await update.message.reply_text(assistant_message)

    except Exception as e:
        logger.error("Claude API error: %s", e)
        # 出错时把刚加的用户消息移除，避免污染历史
        conversation_histories[user_id].pop()
        await update.message.reply_text("⚠️ 抱歉，出现了错误，请稍后再试。")


def main() -> None:
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        raise ValueError("请先设置环境变量 TELEGRAM_BOT_TOKEN")

    app = Application.builder().token(bot_token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("clear", clear))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot 已启动，等待消息...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
