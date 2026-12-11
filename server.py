import asyncio
import json
import uuid
import random
import string

PUBLIC_ROOM_COUNT = 90
ROOM_CAPACITY = 40

rooms = {}
public_rooms = set()

# 90 hizli oyun odasini baslangicta olustur
for i in range(1, PUBLIC_ROOM_COUNT + 1):
    code = f"HIZLI-{i:02d}"
    rooms[code] = {}
    public_rooms.add(code)


def new_room_code():
    while True:
        code = "".join(
            random.choices(string.ascii_uppercase + string.digits, k=6)
        )
        if code not in rooms:
            return code


async def send(writer, data):
    writer.write(json.dumps(data).encode() + b"\n")
    await writer.drain()


async def broadcast(room):
    players = rooms.get(room, {})

    snapshot = {
        player_id: {
            key: value
            for key, value in player.items()
            if key != "writer"
        }
        for player_id, player in list(players.items())
    }

    message = json.dumps(snapshot).encode() + b"\n"

    for player in list(players.values()):
        try:
            player["writer"].write(message)
            await player["writer"].drain()
        except (ConnectionError, OSError):
            pass


async def handle_client(reader, writer):
    player_id = str(uuid.uuid4())[:8]
    room = None

    try:
        data = await reader.readline()
        if not data:
            return

        request = json.loads(data.decode())
        action = request.get("action")

        if action == "create":
            room = new_room_code()
            rooms[room] = {}

        elif action == "join":
            room = str(request.get("room", "")).upper()

            if room not in rooms:
                await send(writer, {"error": "Oda bulunamadi"})
                return

            if room in public_rooms and len(rooms[room]) >= ROOM_CAPACITY:
                await send(writer, {"error": "Oda dolu"})
                return

        elif action == "quick_join":
            available = [
                f"HIZLI-{i:02d}"
                for i in range(1, PUBLIC_ROOM_COUNT + 1)
                if len(rooms[f"HIZLI-{i:02d}"]) < ROOM_CAPACITY
            ]

            if not available:
                await send(writer, {"error": "Tum oyun odalari dolu"})
                return

            room = random.choice(available)

        else:
            await send(writer, {"error": "Gecersiz istek"})
            return

        rooms[room][player_id] = {
            "x": 500,
            "y": 500,
            "angle": 0,
            "score": 0,
            "writer": writer
        }

        await send(writer, {
            "ok": True,
            "id": player_id,
            "room": room
        })

        print(
            "Oyuncu katildi:",
            player_id,
            "Oda:",
            room,
            "Oyuncu sayisi:",
            len(rooms[room])
        )

        await broadcast(room)

        while True:
            data = await reader.readline()
            if not data:
                break

            state = json.loads(data.decode())

            if not isinstance(state, dict):
                continue

            player = rooms[room].get(player_id)
            if player is None:
                break

            for key in ("x", "y", "angle", "score"):
                value = state.get(key)

                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    player[key] = value

            await broadcast(room)

    except (ConnectionError, json.JSONDecodeError, OSError) as e:
        print("Baglanti hatasi:", e)

    finally:
        if room and room in rooms:
            rooms[room].pop(player_id, None)
            await broadcast(room)

            # Hizli oyun odalari silinmez, bos kalinca tekrar kullanilir.
            # Ozel odalar bosalinca silinir.
            if room not in public_rooms and not rooms[room]:
                del rooms[room]

        writer.close()

        try:
            await writer.wait_closed()
        except OSError:
            pass

        print("Oyuncu ayrildi:", player_id)


async def main():
    server = await asyncio.start_server(
        handle_client,
        "0.0.0.0",
        8765
    )

    print("KRAL YILAN ONLINE SUNUCUSU ACILDI!")
    print("Port: 8765")
    print("Hizli oyun odasi:", PUBLIC_ROOM_COUNT)
    print("Oda basina kapasite:", ROOM_CAPACITY)
    print("Toplam teorik kapasite:", PUBLIC_ROOM_COUNT * ROOM_CAPACITY)

    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
