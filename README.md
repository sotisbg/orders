# AstroReflect Orders

Десктоп приложение (Windows) за проследяване на поръчки за огледала:
клиенти → поръчки → отделни огледала с производствен статус (kanban) →
склад на заготовки.

## Разработка

```bash
pip install -r requirements.txt
python run.py
```

Базата данни се съхранява в `%APPDATA%\AstroReflectOrders\orders.db`.

Меню **Файл → Архивирай локално…** прави timestamp-нато копие на базата
в избрана папка (по подразбиране `D:\Pictures\Mirrors\Orders-Backups`).

### Еднократен внос на старите данни

Старата Word табличка се внася само веднъж, с отделен скрипт (не е част
от самото приложение):

```bash
python tools/import_legacy.py <път до старата .docx таблица>
```

## Компилация на EXE + инсталатор

Компилацията става автоматично през GitHub Actions
(`.github/workflows/build.yml`) при push на таг `vX.Y.Z` или ръчно
(`workflow_dispatch`). Резултатът (инсталатор `.exe`) се качва като build
artifact, а при таг - и като GitHub Release.

Локално (изисква инсталиран [Inno Setup](https://jrsoftware.org/isinfo.php)):

```bash
pip install pyinstaller
pyinstaller orders.spec --noconfirm
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=1.0.0 packaging\installer.iss
```

## Издаване на нова версия

```bash
git tag v1.0.0
git push origin v1.0.0
```
