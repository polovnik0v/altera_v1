import asyncio
from datetime import datetime


async def morning_plan_job():
    print(f"[{datetime.utcnow().isoformat()}] Morning plan job placeholder")


async def evening_retro_job():
    print(f"[{datetime.utcnow().isoformat()}] Evening retro job placeholder")


async def main():
    while True:
        await morning_plan_job()
        await evening_retro_job()
        await asyncio.sleep(60 * 60)  # placeholder cadence


if __name__ == "__main__":
    asyncio.run(main())
