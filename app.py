import os
import logging
import sys
import asyncio
import aiohttp
from urllib.parse import urlparse

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# Check for BOT_TOKEN
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    logger.error("❌ BOT_TOKEN not set!")
    sys.exit(1)

logger.info(f"✅ BOT_TOKEN loaded")

# Initialize bot
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# API endpoints (free, no API key required)
TINYURL_API = "https://tinyurl.com/api-create.php"
ISGD_API = "https://is.gd/create.php"

# State for custom alias (optional)
class ShortenStates(StatesGroup):
    waiting_for_url = State()
    waiting_for_custom = State()

def is_valid_url(url: str) -> bool:
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except:
        return False

async def shorten_tinyurl(long_url: str) -> str:
    """Shorten URL using TinyURL (fastest, no API key)"""
    async with aiohttp.ClientSession() as session:
        async with session.get(TINYURL_API, params={"url": long_url}) as resp:
            return await resp.text()

async def shorten_isgd(long_url: str, custom: str = None) -> str:
    """Shorten URL using is.gd (supports custom aliases)"""
    params = {"format": "simple", "url": long_url}
    if custom:
        params["shorturl"] = f"https://is.gd/{custom}"
    async with aiohttp.ClientSession() as session:
        async with session.get(ISGD_API, params=params) as resp:
            if resp.status == 200:
                return await resp.text()
            return None

def get_service_keyboard():
    buttons = [
        [InlineKeyboardButton(text="🔗 TinyURL (Fast)", callback_data="service_tinyurl")],
        [InlineKeyboardButton(text="📝 is.gd (Custom alias)", callback_data="service_isgd")],
        [InlineKeyboardButton(text="❌ Cancel", callback_data="cancel")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@dp.message(Command("start"))
async def start_command(message: types.Message):
    logger.info(f"/start from {message.from_user.id}")
    await message.answer(
        "🔗 *URL Shortener Bot*\n\n"
        "Send me a long URL, and I'll shorten it instantly.\n\n"
        "📌 *How to use:*\n"
        "1. Send me any URL (e.g., https://example.com/very/long/url)\n"
        "2. Choose a shortening service\n"
        "3. Get your short link!\n\n"
        "✨ *Features:*\n"
        "- TinyURL (fast, no setup)\n"
        "- is.gd (custom aliases available)\n"
        "- No API keys needed\n\n"
        "Send me a URL to start!",
        parse_mode="Markdown"
    )

@dp.message(Command("help"))
async def help_command(message: types.Message):
    await message.answer(
        "📖 *Commands:*\n"
        "/start - Start the bot\n"
        "/help - Show this help\n\n"
        "🔗 *Example:*\n"
        "Send: `https://www.example.com/very/long/url/that/needs/shortening`\n\n"
        "I'll reply with: `https://tinyurl.com/abc123`\n\n"
        "For custom alias with is.gd, just type your preferred alias after the URL.",
        parse_mode="Markdown"
    )

@dp.message()
async def handle_url(message: types.Message, state: FSMContext):
    url = message.text.strip()
    
    if not is_valid_url(url):
        await message.answer(
            "❌ Invalid URL. Please send a complete URL including http:// or https://\n\n"
            "Example: `https://example.com/page`",
            parse_mode="Markdown"
        )
        return
    
    await state.update_data(long_url=url)
    await state.set_state(ShortenStates.waiting_for_url)
    
    await message.answer(
        f"📎 *Original URL:*\n`{url[:80]}{'...' if len(url) > 80 else ''}`\n\n"
        f"Choose a shortening service:",
        parse_mode="Markdown",
        reply_markup=get_service_keyboard()
    )

@dp.callback_query(ShortenStates.waiting_for_url)
async def process_service(callback: types.CallbackQuery, state: FSMContext):
    if callback.data == "cancel":
        await state.clear()
        await callback.message.edit_text("❌ Cancelled.")
        await callback.answer()
        return
    
    user_data = await state.get_data()
    long_url = user_data.get("long_url")
    
    await callback.message.edit_text("⏳ Shortening your URL...")
    await callback.answer()
    
    try:
        if callback.data == "service_tinyurl":
            short_url = await shorten_tinyurl(long_url)
            service_name = "TinyURL"
            
            if short_url and "error" not in short_url.lower():
                await callback.message.answer(
                    f"✅ *URL Shortened!*\n\n"
                    f"🔗 **Short URL:** {short_url}\n\n"
                    f"📎 Original: `{long_url[:60]}...`\n\n"
                    f"Click the short URL above to test it.",
                    parse_mode="Markdown",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="📋 Copy Link", callback_data=f"copy_{short_url}")]
                    ])
                )
                await callback.message.delete()
                await state.clear()
            else:
                await callback.message.answer("❌ Failed to shorten. Try another service.")
                
        elif callback.data == "service_isgd":
            await callback.message.edit_text(
                "✏️ *Optional:* Send a custom alias (e.g., `my link`)\n"
                "Or type `skip` to use auto-generated short URL.\n\n"
                "Alias can contain letters, numbers, and underscores only.",
                parse_mode="Markdown"
            )
            await state.update_data(service="isgd")
            await state.set_state(ShortenStates.waiting_for_custom)
            
    except Exception as e:
        logger.error(f"Error: {e}")
        await callback.message.answer("❌ Failed to shorten URL. Please try again.")
        await state.clear()

@dp.message(ShortenStates.waiting_for_custom)
async def process_custom_alias(message: types.Message, state: FSMContext):
    user_data = await state.get_data()
    long_url = user_data.get("long_url")
    custom_input = message.text.strip()
    
    processing_msg = await message.answer("⏳ Processing...")
    
    try:
        if custom_input.lower() == "skip":
            short_url = await shorten_isgd(long_url)
        else:
            # Sanitize custom alias (remove spaces, special chars)
            import re
            custom = re.sub(r'[^a-zA-Z0-9_]', '', custom_input)
            if len(custom) < 3:
                await processing_msg.delete()
                await message.answer("❌ Alias too short (minimum 3 characters). Try again or type `skip`.", parse_mode="Markdown")
                return
            short_url = await shorten_isgd(long_url, custom)
        
        if short_url and "error" not in short_url.lower():
            await processing_msg.delete()
            await message.answer(
                f"✅ *URL Shortened with is.gd!*\n\n"
                f"🔗 **Short URL:** {short_url}\n\n"
                f"📎 Original: `{long_url[:60]}...`",
                parse_mode="Markdown"
            )
        else:
            await processing_msg.delete()
            await message.answer("❌ Failed. Alias might be taken. Type `skip` for auto-generated URL.")
            return
            
    except Exception as e:
        logger.error(f"Error: {e}")
        await processing_msg.delete()
        await message.answer("❌ Failed to shorten. Please try again with /start")
    
    await state.clear()

@dp.callback_query()
async def handle_copy(callback: types.CallbackQuery):
    if callback.data.startswith("copy_"):
        url = callback.data.replace("copy_", "")
        await callback.answer(f"Link copied: {url}", show_alert=True)

async def main():
    logger.info("=" * 45)
    logger.info("🔗 URL SHORTENER BOT STARTING")
    me = await bot.get_me()
    logger.info(f"🤖 Bot: @{me.username}")
    logger.info("=" * 45)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
