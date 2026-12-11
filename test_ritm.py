"""
Teste pentru „Ritm — Planificator de sarcini” (index.html).

Rulare:
    pip install pytest playwright
    python -m playwright install chromium
    pytest test_ritm.py -v

În CI (GitHub Actions) testele rulează automat, vezi .github/workflows/ci-cd.yml.
Alt browser local:  BROWSER=firefox pytest test_ritm.py

Fișierul index.html trebuie să fie în același folder cu acest test.
"""
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

PAGE = (Path(__file__).parent / "index.html").resolve().as_uri()
STORAGE_KEY = "ritm.tasks.v1"


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = getattr(p, os.environ.get("BROWSER", "chromium")).launch()
        yield b
        b.close()


@pytest.fixture
def context(browser):
    ctx = browser.new_context(locale="ro-RO")
    setup_page = ctx.new_page()
    setup_page.goto(PAGE)
    setup_page.evaluate("key => localStorage.removeItem(key)", STORAGE_KEY)
    setup_page.close()
    yield ctx
    ctx.close()


@pytest.fixture
def page(context):
    """Pagina deschisă cu localStorage gol (apar sarcinile exemplu)."""
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(PAGE)
    yield pg
    assert errors == [], f"Erori JavaScript în pagină: {errors}"


def open_with_tasks(context, tasks):
    """Deschide pagina cu o listă de sarcini salvată dinainte în localStorage."""
    pg = context.new_page()
    pg.goto(PAGE)
    pg.evaluate(
        "([k, v]) => localStorage.setItem(k, v)",
        [STORAGE_KEY, json.dumps(tasks)],
    )
    pg.reload()
    return pg


def saved_tasks(pg):
    raw = pg.evaluate("k => localStorage.getItem(k)", STORAGE_KEY)
    return json.loads(raw) if raw else None


def rows(pg):
    return pg.locator("#tasks > li.task")


def add_task(pg, title, category=None):
    pg.fill("#task-title", title)
    if category:
        pg.select_option("#category", category)
    pg.click("button.add")


def test_titlul_paginii(page):
    expect(page).to_have_title("Ritm — Planificator de sarcini")
    expect(page.locator("h1")).to_have_text("Planul tău.")


def test_afiseaza_cele_4_sarcini_exemplu(page):
    expect(rows(page)).to_have_count(4)
    expect(rows(page).first.locator(".task-title")).to_have_text(
        "Trimite propunerea de proiect"
    )


def test_progresul_initial_este_25_la_suta(page):
    expect(page.locator("#percentage")).to_have_text("25%")
    assert page.locator("#progress").evaluate("el => el.value") == 25
    expect(page.locator("#progress-detail")).to_have_text("1 din 4 sarcini finalizate")


def test_data_este_completata(page):
    date = page.locator("#date")
    expect(date).not_to_have_text("")
    assert len(date.get_attribute("datetime")) == 10


def test_etichetele_de_categorie(page):
    tags = rows(page).locator(".tag")
    expect(tags).to_have_text(["Muncă", "Personal", "Studiu", "Personal"])
    expect(tags.nth(1)).to_have_class("tag personal")
    expect(tags.nth(2)).to_have_class("tag study")


def test_adauga_sarcina_noua_la_inceputul_listei(page):
    add_task(page, "Cumpără lapte", "personal")
    expect(rows(page)).to_have_count(5)
    first = rows(page).first
    expect(first.locator(".task-title")).to_have_text("Cumpără lapte")
    expect(first.locator(".tag")).to_have_text("Personal")
    expect(first.locator(".task-check")).not_to_be_checked()


def test_campul_se_goleste_si_ramane_focusat(page):
    add_task(page, "Sarcină test")
    expect(page.locator("#task-title")).to_have_value("")
    expect(page.locator("#task-title")).to_be_focused()


def test_spatiile_de_la_capete_sunt_eliminate(page):
    add_task(page, "   Sună la bancă   ")
    expect(rows(page).first.locator(".task-title")).to_have_text("Sună la bancă")


def test_nu_adauga_sarcina_goala(page):
    page.click("button.add")
    expect(rows(page)).to_have_count(4)


def test_nu_adauga_sarcina_doar_cu_spatii(page):
    add_task(page, "     ")
    expect(rows(page)).to_have_count(4)
    msg = page.locator("#task-title").evaluate("el => el.validationMessage")
    assert msg == "Scrie un titlu pentru sarcină."


def test_titlul_este_limitat_la_120_caractere(page):
    page.fill("#task-title", "a" * 200)
    assert len(page.input_value("#task-title")) == 120


def test_titlul_cu_html_este_afisat_ca_text(page):
    add_task(page, "<b>bold</b>")
    expect(rows(page).first.locator(".task-title")).to_have_text("<b>bold</b>")
    assert rows(page).first.locator(".task-title b").count() == 0


def test_adaugarea_actualizeaza_progresul(page):
    add_task(page, "Încă una")
    expect(page.locator("#percentage")).to_have_text("20%")
    expect(page.locator("#progress-detail")).to_have_text("1 din 5 sarcini finalizate")


def test_anunt_pentru_cititorul_de_ecran_la_adaugare(page):
    add_task(page, "Citește un capitol")
    expect(page.locator("#announcement")).to_have_text(
        "Sarcină adăugată: Citește un capitol"
    )


def test_bifarea_finalizeaza_sarcina(page):
    rows(page).first.locator(".task-check").check()
    expect(page.locator("#percentage")).to_have_text("50%")
    expect(page.locator("#announcement")).to_have_text(
        "Sarcină finalizată: Trimite propunerea de proiect"
    )
    deco = rows(page).first.locator(".task-title").evaluate(
        "el => getComputedStyle(el).textDecorationLine"
    )
    assert deco == "line-through"


def test_debifarea_reactiveaza_sarcina(page):
    last = rows(page).last.locator(".task-check")
    expect(last).to_be_checked()
    last.uncheck()
    expect(page.locator("#percentage")).to_have_text("0%")
    expect(page.locator("#announcement")).to_have_text(
        "Sarcină reactivată: Pregătește lista pentru săptămâna asta"
    )


def test_click_pe_titlu_bifeaza_sarcina(page):
    rows(page).first.locator(".task-title").click()
    expect(rows(page).first.locator(".task-check")).to_be_checked()


def test_toate_bifate_inseamna_100_la_suta(page):
    for i in range(3):
        rows(page).nth(i).locator(".task-check").check()
    expect(page.locator("#percentage")).to_have_text("100%")
    expect(page.locator("#progress-detail")).to_have_text("4 din 4 sarcini finalizate")


def test_stergerea_sarcinii(page):
    rows(page).first.locator(".delete").click()
    expect(rows(page)).to_have_count(3)
    expect(page.locator(".task-title", has_text="Trimite propunerea")).to_have_count(0)
    expect(page.locator("#announcement")).to_have_text(
        "Sarcină ștearsă: Trimite propunerea de proiect"
    )


def test_butonul_de_stergere_are_eticheta_accesibila(page):
    expect(rows(page).first.locator(".delete")).to_have_attribute(
        "aria-label", "Șterge sarcina: Trimite propunerea de proiect"
    )


def test_focusul_trece_la_urmatorul_buton_dupa_stergere(page):
    rows(page).first.locator(".delete").click()
    expect(rows(page).first.locator(".delete")).to_be_focused()


def test_stergerea_tuturor_arata_mesajul_gol(page):
    while rows(page).count():
        rows(page).first.locator(".delete").click()
    expect(page.locator("#empty")).to_be_visible()
    expect(page.locator("#empty")).to_have_text("Lista e goală. Adaugă prima ta sarcină.")
    expect(page.locator("#percentage")).to_have_text("0%")
    expect(page.locator("#progress-detail")).to_have_text("Nicio sarcină adăugată")


def test_singular_o_sarcina(context):
    pg = open_with_tasks(
        context, [{"id": "a", "title": "Unica", "category": "work", "done": True}]
    )
    expect(pg.locator("#progress-detail")).to_have_text("1 din 1 sarcină finalizată")
    expect(pg.locator("#percentage")).to_have_text("100%")


def test_filtrul_active(page):
    page.click("[data-filter=active]")
    expect(rows(page)).to_have_count(3)
    expect(page.locator("[data-filter=active]")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("[data-filter=all]")).to_have_attribute("aria-pressed", "false")


def test_filtrul_finalizate(page):
    page.click("[data-filter=done]")
    expect(rows(page)).to_have_count(1)
    expect(rows(page).first.locator(".task-title")).to_have_text(
        "Pregătește lista pentru săptămâna asta"
    )


def test_filtrul_toate(page):
    page.click("[data-filter=done]")
    page.click("[data-filter=all]")
    expect(rows(page)).to_have_count(4)


def test_bifarea_in_filtrul_active_ascunde_sarcina(page):
    page.click("[data-filter=active]")
    rows(page).first.locator(".task-check").click()
    expect(rows(page)).to_have_count(2)
    expect(rows(page).first.locator(".task-check")).to_be_focused()


def test_mesaj_gol_pentru_filtrul_active(page):
    page.click("[data-filter=active]")
    while rows(page).count():
        rows(page).first.locator(".task-check").click()
    expect(page.locator("#empty")).to_have_text("Nu ai nicio sarcină activă.")
    expect(page.locator("[data-filter=active]")).to_be_focused()


def test_mesaj_gol_pentru_filtrul_finalizate(page):
    rows(page).last.locator(".task-check").uncheck()
    page.click("[data-filter=done]")
    expect(page.locator("#empty")).to_have_text("Încă nu ai finalizat nicio sarcină.")


def test_adaugarea_in_filtrul_finalizate_comuta_pe_toate(page):
    page.click("[data-filter=done]")
    add_task(page, "Sarcină nouă")
    expect(page.locator("[data-filter=all]")).to_have_attribute("aria-pressed", "true")
    expect(rows(page).first.locator(".task-title")).to_have_text("Sarcină nouă")


def test_adaugarea_in_filtrul_active_ramane_pe_active(page):
    page.click("[data-filter=active]")
    add_task(page, "Altă sarcină")
    expect(page.locator("[data-filter=active]")).to_have_attribute("aria-pressed", "true")
    expect(rows(page)).to_have_count(4)


def test_exemplele_nu_sunt_salvate_pana_la_prima_modificare(page):
    assert saved_tasks(page) is None


def test_sarcina_adaugata_ramane_dupa_reincarcare(page):
    add_task(page, "Persistentă", "study")
    page.reload()
    expect(rows(page)).to_have_count(5)
    first = rows(page).first
    expect(first.locator(".task-title")).to_have_text("Persistentă")
    expect(first.locator(".tag")).to_have_text("Studiu")


def test_bifarea_ramane_dupa_reincarcare(page):
    rows(page).first.locator(".task-check").check()
    page.reload()
    expect(rows(page).first.locator(".task-check")).to_be_checked()
    expect(page.locator("#percentage")).to_have_text("50%")


def test_stergerea_ramane_dupa_reincarcare(page):
    rows(page).first.locator(".delete").click()
    page.reload()
    expect(rows(page)).to_have_count(3)


def test_lista_goala_salvata_nu_readuce_exemplele(page):
    while rows(page).count():
        rows(page).first.locator(".delete").click()
    page.reload()
    expect(rows(page)).to_have_count(0)
    assert saved_tasks(page) == []


def test_formatul_datelor_salvate(page):
    add_task(page, "Format", "work")
    task = saved_tasks(page)[0]
    assert set(task) == {"id", "title", "category", "done"}
    assert task["title"] == "Format"
    assert task["category"] == "work"
    assert task["done"] is False
    assert isinstance(task["id"], str) and task["id"]


def test_id_uri_unice(page):
    for i in range(5):
        add_task(page, f"Sarcina {i}")
    ids = [t["id"] for t in saved_tasks(page)]
    assert len(ids) == len(set(ids))


def test_json_invalid_in_storage_arata_exemplele(context):
    pg = context.new_page()
    pg.goto(PAGE)
    pg.evaluate("k => localStorage.setItem(k, '{nu e json')", STORAGE_KEY)
    pg.reload()
    expect(rows(pg)).to_have_count(4)


def test_storage_care_nu_e_lista_arata_exemplele(context):
    pg = open_with_tasks(context, {"nu": "lista"})
    expect(rows(pg)).to_have_count(4)


def test_storage_blocat_afiseaza_avertismentul(browser):
    ctx = browser.new_context()
    ctx.add_init_script("""
        Object.defineProperty(window, 'localStorage', {
            get() { throw new DOMException('blocat', 'SecurityError'); }
        });
    """)
    pg = ctx.new_page()
    pg.goto(PAGE)
    expect(pg.locator("#storage-notice")).to_be_visible()
    add_task(pg, "Fără salvare")
    expect(rows(pg)).to_have_count(5)
    expect(pg.locator("#storage-notice")).to_be_visible()
    ctx.close()


def test_pe_mobil_panourile_sunt_una_sub_alta(browser):
    ctx = browser.new_context(viewport={"width": 375, "height": 800})
    pg = ctx.new_page()
    pg.goto(PAGE)
    tasks_box = pg.locator(".panel").first.bounding_box()
    form_box = pg.locator(".new-task").bounding_box()
    assert form_box["y"] > tasks_box["y"] + tasks_box["height"] - 1
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    ctx.close()


def test_pe_desktop_panourile_sunt_alaturate(page):
    page.set_viewport_size({"width": 1280, "height": 800})
    tasks_box = page.locator(".panel").first.bounding_box()
    form_box = page.locator(".new-task").bounding_box()
    assert form_box["x"] > tasks_box["x"] + tasks_box["width"] - 1
