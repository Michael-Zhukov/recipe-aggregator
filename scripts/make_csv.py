import csv
import json
import random
from pathlib import Path


def main() -> None:
    random.seed(7)

    categories = [
        "Супи",
        "Основні страви",
        "Салати",
        "Десерти",
    ]

    ingredients = [
        "Картопля",
        "Буряк",
        "Морква",
        "Рис",
        "Гречка",
        "Борошно",
        "Сир",
        "Яблуко",
    ]

    source_path = Path("data/large.jsonl")
    output_path = Path("data/extra.csv")

    fields = [
        "title",
        "category",
        "cooking_time",
        "main_ingredient",
    ]

    with output_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fields,
            delimiter=";",
        )

        writer.writeheader()

        # 500 дублікатів із наявного джерела.
        duplicates = 0

        with source_path.open(encoding="utf-8") as source:
            for line in source:
                row = json.loads(line)

                if not row["title"]:
                    continue

                writer.writerow(row)
                duplicates += 1

                if duplicates == 500:
                    break

        if duplicates != 500:
            raise ValueError("Недостатньо записів у джерелі")

        # 4490 нових унікальних рецептів.
        for i in range(4490):
            writer.writerow(
                {
                    "title": f"CSV рецепт {i}",
                    "category": random.choice(categories),
                    "cooking_time": str(random.randint(10, 180)),
                    "main_ingredient": random.choice(ingredients),
                }
            )

        # 10 некоректних записів.
        for _ in range(10):
            writer.writerow(
                {
                    "title": "",
                    "category": "Супи",
                    "cooking_time": "30",
                    "main_ingredient": "Картопля",
                }
            )

    print(f"Створено 5000 записів: {output_path}")
    print("Нових унікальних рецептів: 4490")
    print("Дублікатів відносно JSONL: 500")
    print("Некоректних записів: 10")


if __name__ == "__main__":
    main()
