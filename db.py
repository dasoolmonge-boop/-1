import aiosqlite
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime

DB_NAME = "flowers.db"

# ==================== ИНИЦИАЛИЗАЦИЯ БД ====================
async def init_db() -> None:
    """Создать таблицы базы данных, если их нет"""
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS bouquets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price INTEGER NOT NULL CHECK(price > 0),
            description TEXT DEFAULT '',
            photo_id TEXT NOT NULL,
            is_available BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        await db.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bouquet_id INTEGER NOT NULL,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT NOT NULL,
            status TEXT DEFAULT 'active' CHECK(status IN ('active','completed','cancelled')),
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP NULL,
            FOREIGN KEY(bouquet_id) REFERENCES bouquets(id) ON DELETE SET NULL
        )""")
        # Индексы
        await db.execute("CREATE INDEX IF NOT EXISTS idx_bouquets_available ON bouquets(is_available)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_bouquet ON orders(bouquet_id)")
        await db.commit()
    print("✅ База данных инициализирована")


# ==================== БУКЕТЫ ====================
async def add_bouquet(name: str, price: int, description: str, photo_id: str) -> int:
    """Добавить букет"""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "INSERT INTO bouquets (name, price, description, photo_id, is_available) VALUES (?, ?, ?, ?, 1)",
            (name, price, description, photo_id)
        )
        await db.commit()
        return cursor.lastrowid


async def get_available_bouquets() -> List[Tuple]:
    """Получить доступные букеты"""
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT id, name, price, description, photo_id FROM bouquets WHERE is_available = 1 ORDER BY created_at DESC"
        ) as cur:
            return await cur.fetchall()


async def get_bouquet_info(bouquet_id: int) -> Optional[Tuple]:
    """Информация о букете для бота"""
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT name, price, description, photo_id, is_available FROM bouquets WHERE id = ?",
            (bouquet_id,)
        ) as cur:
            return await cur.fetchone()


async def update_bouquet(bouquet_id: int, **kwargs) -> bool:
    """Обновить любые поля букета"""
    if not kwargs:
        return False
    valid_fields = ['name', 'price', 'description', 'photo_id', 'is_available']
    updates = []
    params = []
    for k, v in kwargs.items():
        if k in valid_fields:
            updates.append(f"{k} = ?")
            params.append(v)
    if not updates:
        return False
    params.append(bouquet_id)
    query = f"UPDATE bouquets SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?"
    try:
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute(query, tuple(params))
            await db.commit()
            return True
    except Exception as e:
        print(f"Ошибка при обновлении букета: {e}")
        return False


async def delete_bouquet(bouquet_id: int) -> bool:
    """Удалить букет"""
    try:
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute("DELETE FROM bouquets WHERE id = ?", (bouquet_id,))
            await db.execute("UPDATE orders SET bouquet_id = NULL WHERE bouquet_id = ?", (bouquet_id,))
            await db.commit()
            return True
    except Exception as e:
        print(f"Ошибка при удалении букета: {e}")
        return False


async def mark_bouquet_as_unavailable(bouquet_id: int) -> bool:
    """Сделать букет недоступным"""
    try:
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute("UPDATE bouquets SET is_available = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (bouquet_id,))
            await db.commit()
            return True
    except Exception as e:
        print(f"Ошибка при пометке букета как недоступного: {e}")
        return False


async def restore_all_bouquets() -> bool:
    """Сделать все букеты доступными"""
    try:
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute("UPDATE bouquets SET is_available = 1, updated_at = CURRENT_TIMESTAMP WHERE is_available = 0")
            await db.commit()
            return True
    except Exception as e:
        print(f"Ошибка при восстановлении букетов: {e}")
        return False


# ==================== ЗАКАЗЫ ====================
async def create_order(bouquet_id: int, customer_name: str, phone: str, address: str, notes: str = "") -> int:
    """Создать заказ и пометить букет недоступным"""
    async with aiosqlite.connect(DB_NAME) as db:
        cursor = await db.execute(
            "INSERT INTO orders (bouquet_id, customer_name, phone, address, notes) VALUES (?, ?, ?, ?, ?)",
            (bouquet_id, customer_name, phone, address, notes)
        )
        await db.execute("UPDATE bouquets SET is_available = 0 WHERE id = ?", (bouquet_id,))
        await db.commit()
        return cursor.lastrowid


async def get_active_orders() -> List[Tuple]:
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT id, bouquet_id, customer_name, phone, address, created_at FROM orders WHERE status='active' ORDER BY created_at DESC"
        ) as cur:
            return await cur.fetchall()


async def get_completed_orders(limit: int = 50) -> List[Tuple]:
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute(
            "SELECT id, bouquet_id, customer_name, phone, address, created_at, completed_at FROM orders WHERE status='completed' ORDER BY completed_at DESC LIMIT ?",
            (limit,)
        ) as cur:
            return await cur.fetchall()


async def complete_order(order_id: int) -> bool:
    """Пометить заказ выполненным"""
    try:
        async with aiosqlite.connect(DB_NAME) as db:
            await db.execute("UPDATE orders SET status='completed', completed_at=CURRENT_TIMESTAMP WHERE id=?", (order_id,))
            await db.commit()
            return True
    except Exception as e:
        print(f"Ошибка при выполнении заказа: {e}")
        return False


# ==================== СТАТИСТИКА ====================
async def get_order_stats() -> Dict[str, Any]:
    stats = {}
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT COUNT(*) as total FROM orders") as cur:
            stats['total'] = (await cur.fetchone())['total']
        async with db.execute("SELECT COUNT(*) as active FROM orders WHERE status='active'") as cur:
            stats['active'] = (await cur.fetchone())['active']
        async with db.execute("SELECT COUNT(*) as completed FROM orders WHERE status='completed'") as cur:
            stats['completed'] = (await cur.fetchone())['completed']
        async with db.execute("SELECT COUNT(*) as cancelled FROM orders WHERE status='cancelled'") as cur:
            stats['cancelled'] = (await cur.fetchone())['cancelled']
        async with db.execute("SELECT COUNT(*) as available_bouquets FROM bouquets WHERE is_available = 1") as cur:
            stats['available_bouquets'] = (await cur.fetchone())['available_bouquets']
        async with db.execute("SELECT COUNT(*) as total_bouquets FROM bouquets") as cur:
            stats['total_bouquets'] = (await cur.fetchone())['total_bouquets']
    return stats


# ==================== ТЕСТОВЫЕ ДАННЫЕ ====================
async def add_test_data() -> None:
    """Добавить тестовые букеты и заказы"""
    async with aiosqlite.connect(DB_NAME) as db:
        test_bouquets = [
            ("Розовая мечта", 2500, "Букет из 25 роз с зеленью",
             "AgACAgIAAxkBAAMTZ8IqjL8NYoYt_DvKz-3r9GpuhjoAAj_YMRt1-oFJ6HWRjzNW-vIBAAMCAAN4AAM1BA", 1),
            ("Нежность", 1800, "Букет из белых роз и гипсофилы",
             "AgACAgIAAxkBAAMUZ8Iqkq7PQ7CYyABpOnf6nvhA_wUAAkDYMRt1-oFJz4iKnB9ciNoBAAMCAAN4AAM1BA", 1),
        ]
        for bouquet in test_bouquets:
            await db.execute(
                "INSERT INTO bouquets (name, price, description, photo_id, is_available) VALUES (?, ?, ?, ?, ?)",
                bouquet
            )

        test_orders = [
            (1, "Иван Иванов", "+7 900 123-45-67", "ул. Ленина, 10, кв. 5", "active"),
            (2, "Мария Петрова", "+7 901 234-56-78", "пр. Мира, 25, кв. 12", "completed")
        ]
        for order in test_orders:
            await db.execute(
                "INSERT INTO orders (bouquet_id, customer_name, phone, address, status) VALUES (?, ?, ?, ?, ?)",
                order
            )
        await db.commit()
    print("✅ Тестовые данные добавлены")
