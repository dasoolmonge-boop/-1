import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardRemove
)

from db import (
    init_db,
    get_available_bouquets,
    get_bouquet_info,
    add_bouquet,
    update_bouquet,
    delete_bouquet,
    mark_bouquet_as_unavailable,
    restore_all_bouquets,
    create_order,
    get_active_orders,
    get_completed_orders,
    complete_order
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------- Настройки ----------------------
TOKEN = "8582185333:AAF7UK0lvUmgxTkVTQkiY0021jFOmHxK334"
ADMIN_ID = 1066867845

bot = Bot(token=TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ---------------------- Состояния ----------------------
class AddBouquet(StatesGroup):
    waiting_for_photo = State()
    waiting_for_name_price = State()
    waiting_for_description = State()

class UserOrder(StatesGroup):
    waiting_for_customer_data = State()

# ---------------------- Клавиатуры ----------------------
def get_user_main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💐 Букеты"), KeyboardButton(text="🛒 Сделать заказ")],
            [KeyboardButton(text="📞 Контакты"), KeyboardButton(text="ℹ️ О нас")]
        ],
        resize_keyboard=True
    )

def get_admin_main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💐 Букеты"), KeyboardButton(text="🛒 Сделать заказ")],
            [KeyboardButton(text="📞 Контакты"), KeyboardButton(text="ℹ️ О нас")],
            [KeyboardButton(text="⚙️ Админ-панель")]
        ],
        resize_keyboard=True
    )

def get_admin_panel_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить букет"), KeyboardButton(text="📋 Активные заказы")],
            [KeyboardButton(text="✅ Выполненные заказы"), KeyboardButton(text="✏️ Редактировать букет")],
            [KeyboardButton(text="🔙 Назад в меню")]
        ],
        resize_keyboard=True
    )

def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

# ---------------------- /start ----------------------
@dp.message(Command("start"))
async def start(msg: types.Message):
    if is_admin(msg.from_user.id):
        await msg.answer(
            "🌸 Добро пожаловать в «Мне розы Кызыл»!\nВы вошли как администратор.",
            reply_markup=get_admin_main_keyboard()
        )
    else:
        await msg.answer(
            "🌸 Добро пожаловать в «Мне розы Кызыл»!\nПодберём идеальный букет для любого повода 💐",
            reply_markup=get_user_main_keyboard()
        )

# ---------------------- Главное меню ----------------------
@dp.message(F.text == "🔙 Назад в меню")
async def back_to_menu(msg: types.Message):
    await msg.answer(
        "Вы в главном меню 🌷",
        reply_markup=get_admin_main_keyboard() if is_admin(msg.from_user.id) else get_user_main_keyboard()
    )

# ---------------------- Админ-панель ----------------------
@dp.message(F.text == "⚙️ Админ-панель")
async def admin_panel(msg: types.Message):
    if is_admin(msg.from_user.id):
        await msg.answer("⚙️ Панель администратора", reply_markup=get_admin_panel_keyboard())

# ---------------------- Добавление букета ----------------------
@dp.message(F.text == "➕ Добавить букет")
async def add_bouquet_start(msg: types.Message, state: FSMContext):
    if not is_admin(msg.from_user.id):
        return
    await msg.answer("📸 Отправьте фото букета", reply_markup=ReplyKeyboardRemove())
    await state.set_state(AddBouquet.waiting_for_photo)

@dp.message(AddBouquet.waiting_for_photo, F.photo)
async def add_bouquet_photo(msg: types.Message, state: FSMContext):
    await state.update_data(photo_id=msg.photo[-1].file_id)
    await msg.answer("Введите название и цену букета через запятую (например: Розовая мечта, 2500):")
    await state.set_state(AddBouquet.waiting_for_name_price)

@dp.message(AddBouquet.waiting_for_name_price)
async def add_bouquet_name_price(msg: types.Message, state: FSMContext):
    try:
        name, price = map(str.strip, msg.text.split(",", 1))
        price = int(price)
    except Exception:
        await msg.answer("Неверный формат. Используйте: название, цена (только цифры).")
        return
    await state.update_data(name=name, price=price)
    await msg.answer("📝 Введите описание букета:")
    await state.set_state(AddBouquet.waiting_for_description)

@dp.message(AddBouquet.waiting_for_description)
async def add_bouquet_description(msg: types.Message, state: FSMContext):
    data = await state.get_data()
    await add_bouquet(data["name"], data["price"], msg.text, data["photo_id"])
    await msg.answer("✅ Букет добавлен!", reply_markup=get_admin_panel_keyboard())
    await state.clear()

# ---------------------- Просмотр букетов ----------------------
@dp.message(F.text == "💐 Букеты")
async def show_bouquets(msg: types.Message):
    bouquets = await get_available_bouquets()
    if not bouquets:
        await msg.answer("Пока нет доступных букетов 🌸")
        return
    for b in bouquets:
        bouquet_id, name, price, description, photo_id = b
        buttons = [[InlineKeyboardButton(text="🛒 Заказать", callback_data=f"order:{bouquet_id}")]]
        await msg.answer_photo(
            photo=photo_id,
            caption=f"💐 *{name}*\n💰 *{price} ₽*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )
        await msg.answer(description)

# ---------------------- Создание заказа ----------------------
@dp.message(F.text == "🛒 Сделать заказ")
async def start_order(msg: types.Message, state: FSMContext):
    await msg.answer(
        "Пожалуйста, введите данные для заказа в формате:\n"
        "Имя, Номер телефона, Адрес доставки\n\n"
        "Пример:\nИван Иванов, +7 900 123-45-67, ул. Ленина 10, кв.5"
    )
    await state.set_state(UserOrder.waiting_for_customer_data)

@dp.message(UserOrder.waiting_for_customer_data)
async def order_customer_data(msg: types.Message, state: FSMContext):
    try:
        name, phone, address = map(str.strip, msg.text.split(",", 2))
    except Exception:
        await msg.answer("Неверный формат. Введите: Имя, Телефон, Адрес")
        return
    # Здесь можно выбрать первый доступный букет для примера
    bouquets = await get_available_bouquets()
    if not bouquets:
        await msg.answer("Пока нет доступных букетов 🌸")
        await state.clear()
        return
    bouquet = bouquets[0]
    bouquet_id, bouquet_name, bouquet_price, _, _ = bouquet
    await mark_bouquet_as_unavailable(bouquet_id)
    order_id = await create_order(bouquet_id, name, phone, address)
    await bot.send_message(
        ADMIN_ID,
        f"🆕 Новый заказ №{order_id}\n💐 {bouquet_name}\n👤 {name}\n📞 {phone}\n📍 {address}"
    )
    await msg.answer("✅ Заказ принят! Мы уже готовим ваш букет 🌷", reply_markup=get_user_main_keyboard())
    await state.clear()

# ---------------------- Запуск ----------------------
async def main():
    await init_db()
    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
