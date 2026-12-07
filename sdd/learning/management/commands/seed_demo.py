from django.core.management.base import BaseCommand

from learning.catalog import catalog_write
from learning.models import DemoMaterial
from learning.services import save_question, save_subject, save_topic

DATA = [
    ("math", "Математика", [
        ("derivatives", "Производные", [
            ("Что описывает производная функции?", "Мгновенную скорость изменения", ["Площадь под графиком", "Среднее значение"], "Производная — предел отношения приращений."),
            ("Чему равна производная константы?", "Нулю", ["Единице", "Самой константе"], "Константа не меняется при изменении аргумента."),
            ("Какова производная x²?", "2x", ["x", "x³ / 3"], "Для xⁿ производная равна n·xⁿ⁻¹."),
        ]),
        ("probability", "Вероятность", [
            ("Какова вероятность достоверного события?", "1", ["0", "0,5"], "Достоверное событие происходит всегда."),
            ("Сколько исходов у броска обычного кубика?", "6", ["2", "12"], "У кубика шесть граней."),
            ("Какова вероятность орла у симметричной монеты?", "1/2", ["1/3", "1"], "Два равновероятных исхода."),
        ]),
    ]),
    ("programming", "Основы программирования", [
        ("python", "Python: основы", [
            ("Какая структура хранит пары ключ — значение?", "Словарь", ["Список", "Множество"], "dict сопоставляет ключам значения."),
            ("Какое значение возвращает len([1, 2, 3])?", "3", ["2", "4"], "len возвращает количество элементов."),
            ("Какой оператор проверяет равенство?", "==", ["=", "!="], "= присваивает, == сравнивает."),
        ]),
        ("databases", "Базы данных", [
            ("Что обеспечивает первичный ключ?", "Уникальность идентификатора строки", ["Сортировку по алфавиту", "Шифрование"], "PRIMARY KEY также запрещает NULL."),
            ("Какой SQL-оператор читает строки?", "SELECT", ["INSERT", "DELETE"], "SELECT формирует результирующую выборку."),
            ("Что делает ROLLBACK?", "Отменяет незавершённую транзакцию", ["Сохраняет транзакцию", "Создаёт индекс"], "COMMIT фиксирует, ROLLBACK отменяет."),
        ]),
    ]),
]


def retained(key, field, factory):
    reference = DemoMaterial.objects.filter(pk=key).first()
    if reference:
        return getattr(reference, field)  # NULL is a tombstone: do not recreate manually deleted data.
    obj = factory()
    DemoMaterial.objects.create(key=key, **{field: obj})
    return obj


class Command(BaseCommand):
    help = "Добавить независимый демонабор без аккаунтов; повтор сохраняет правки и удаления."

    def handle(self, *args, **options):
        with catalog_write():
            for subject_key, title, topics in DATA:
                subject = retained(subject_key, "subject", lambda: save_subject(title=title))
                if subject is None:
                    continue
                for topic_key, title, questions in topics:
                    key = f"{subject_key}.{topic_key}"
                    topic = retained(key, "topic", lambda: save_topic(subject_id=subject.pk, title=title))
                    if topic is None:
                        continue
                    for i, (prompt, answer, wrong, explanation) in enumerate(questions, 1):
                        retained(f"{key}.{i}", "question", lambda: save_question(topic_id=topic.pk,
                            prompt=prompt, answer=answer, explanation=explanation, position=i,
                            options=[{"text": answer, "correct": True}] + [{"text": text} for text in wrong]))
        self.stdout.write(self.style.SUCCESS("Демоматериалы добавлены; существующие правки сохранены. Аккаунты не создавались."))
