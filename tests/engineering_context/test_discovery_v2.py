from __future__ import annotations

import json
import io
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from automation.engineering_context.context_solver import build_repo_route
from automation.engineering_context.repo_profile import profile_repo
from automation.engineering_context.task_descriptor import describe_task


ROOT = Path(__file__).resolve().parents[2]
EMPTY = {"detected": {"capabilities": {}}}


class DiscoveryRoutingTests(unittest.TestCase):
    def test_owner_record_questions_abstain_without_hiding_engineering_search(self):
        from automation.engineering_context.discovery import build_discovery, search
        from automation.engineering_context.discovery_rules import owner_record_lookup

        index = build_discovery(ROOT)
        for task in ("precio de Agurto", "¿Cuánto cobra Agurto?", "¿Cuáles son las tarifas vigentes de Agurto?",
                     "Agurto pricing", "How much does Agurto charge?", "What is Agurto's current pricing?",
                     "What are the prices for Agurto?", "What is the current price of Agurto?",
                     "What are the rates for Agurto?",
                     "¿Qué precios tiene Agurto?", "precio de Agurto" + " " * 250,
                     "¿Qué precios ofrece Agurto?", "¿Qué tarifas maneja Lumen?",
                     "¿Cuánto vale Agurto?", "¿Cuánto vale Ágora?", "How much does agurto cost?",
                     "¿Me puedes mostrar los precios de Agurto?", "Muéstrame las tarifas de Lumen",
                     "What does Agurto charge?", "What rates does Lumen charge?", "What are Agurto prices?",
                     "What does PostgreSQL cost?", "What are Cloudflare prices?", "¿Qué precios ofrece agurto?",
                     "Can you show me Agurto’s prices?", "What’s Agurto’s current pricing?",
                     "cartera de Library", "¿Qué proyectos incluye la cartera de Library?", "Library portfolio",
                     "What is the portfolio of Library?", "¿Qué incluye la cartera de Library?",
                     "Library portfolio authority", "Which projects belong to the Library portfolio?",
                     "¿Qué hay en la cartera de Library?", "¿Qué proyectos tiene Library en cartera?",
                     "What’s in Library’s portfolio?", "What projects are in Library's portfolio?",
                     "What does the Library portfolio include?", "What is in the Lumen OS portfolio?",
                     "precios de la tienda", "tarifas de Lumen", "Lumen portfolio"):
            with self.subTest(task=task):
                self.assertTrue(owner_record_lookup(task))
                self.assertFalse(search(index, task))
        for task, expected in (
            ("SEO pricing", "ref-search-visibility-pricing-spain-2026-11"),
            ("benchmark de precios SEO", "ref-search-visibility-pricing-spain-2026-11"),
            ("¿Me puedes mostrar los precios de posicionamiento?", "ref-search-visibility-pricing-spain-2026-11"),
            ("Muéstrame precios de consultoría", "ref-search-visibility-pricing-spain-2026-11"),
            ("What’s the price of advertising?", "ref-search-visibility-pricing-spain-2026-11"),
            ("Library portfolio: revisar dependencias y CI", "std-dependency-supply-chain-baseline"),
            ("precio de Agurto; revisa el aislamiento de datos entre clientes", "pat-authorization-privileged-boundaries"),
            ("¿Qué precios ofrece Agurto? Revisa el aislamiento de datos entre clínicas",
             "pat-authorization-privileged-boundaries"),
            ("pat-public-marketing-hero-motion", "pat-public-marketing-hero-motion"),
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task, limit=1)[0]["id"], expected)
        for task in ("review pricing", "design portfolio", "Agurto pricing page accessibility",
                     "API pricing", "SaaS pricing", "provider pricing", "case-study portfolio",
                     "precios de API", "tarifas de API", "precios de SaaS", "What is the pricing for APIs?",
                     "What is the market price?", "precios de España", "exchange rates", "frame rates",
                     "dynamic pricing", "conversion rates",
                     "precios de mercado", "precios de referencia", "precios de la competencia",
                     "What is the price of storage?", "What does hosting charge?", "What does it cost?",
                     "¿Qué precios ofrece hosting?", "¿Me puedes mostrar los precios de SaaS?",
                     "What’s in design’s portfolio?", "What projects are in the design portfolio?",
                     "What is in the product portfolio?",
                     "What is in the Library portfolio? Check permissions", 'Translate "What does Agurto charge?"',
                     "diseño de API de tarifas de Agurto", "library selection and dependencies"):
            with self.subTest(task=task):
                self.assertTrue(search(index, task))
        # A generic query may have no lexical matches. It must not be sent to a product owner.
        for task in (
            "¿Qué hay en la cartera de proyectos?", "¿Qué hay en la cartera de productos?", "tarifas de mercado",
            "¿Cuánto vale migrar?", "¿Cuánto vale desplegar?", "¿Cuánto vale automatizar?",
            "Can you show me the prices for software?", "What rates does consulting charge?",
            "¿Qué hay en la cartera de clientes?", "¿Qué hay en la cartera de inversión?",
            "What projects are in marketing’s portfolio?", "What’s in the Investment portfolio?",
            "What does migration cost?", "What does deployment cost?", "What does development cost?",
            "What does the infrastructure portfolio include?", "What is in the CI portfolio?",
            "What does API OS cost?", "What is in the SEO OS portfolio?", "What are Database prices?",
            "Compare Cloudflare prices with alternatives", "Review PostgreSQL migration costs",
        ):
            self.assertFalse(owner_record_lookup(task), task)
        self.assertTrue(search(index, "precio de Agurto", historical=True))

    def test_owner_record_distinguishes_price_modifiers_from_names(self):
        from automation.engineering_context.discovery_rules import owner_record_lookup

        for modifier in ("Subscription", "Tiered", "Fixed", "Variable", "Recurring", "Hourly",
                         "Daily", "Weekly", "Monthly", "Quarterly", "Annual", "Yearly"):
            for task in (f"What are {modifier} prices?", f"What is {modifier} pricing?",
                         f"What is the {modifier} price list?", f"{modifier} pricing"):
                self.assertFalse(owner_record_lookup(task), task)
        for task in ("What are Agurto prices?", "What is Subscription OS pricing?", "Annual portfolio",
                     "What is the price of Subscription?", "What is the Annual OS price list?"):
            self.assertTrue(owner_record_lookup(task), task)

    def test_owner_record_cli_keeps_discovery_and_local_controls_separate(self):
        from automation.engineering_context.cli import main

        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "AGENTS.md").write_text("private instruction sentinel", encoding="utf-8")

            def invoke(*args):
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(list(args)), 0)
                self.assertNotIn("private instruction sentinel", output.getvalue())
                return json.loads(output.getvalue())

            result = invoke("search", "--root", str(ROOT), "--query", "precio de Agurto")
            self.assertEqual((result["status"], result["results"]), ("no-match-needs-discovery", []))
            self.assertEqual(result["reason"], "owner_source_required")
            for task in ("Library portfolio", "What’s in Library’s portfolio?"):
                explain = invoke("explain", "--root", str(ROOT), "--repo", directory, "--task", task)
                self.assertEqual((explain["reading"], explain["reason"]), ([], "owner_source_required"))
                self.assertEqual(explain["repo_route"]["resolved"], {"repository-instructions": ["AGENTS.md"]})
            for task in ("precios de Agurto", "¿Qué precios ofrece Agurto?"):
                context = invoke("context", "--handbook", str(ROOT / "machine-readable/compiled"), "--repo", directory,
                                 "--mode", "verify", "--task", task, "--changed", "src/permissions.ts")
                self.assertEqual(context["discovery"]["reason"], "owner_source_required")
                self.assertEqual(context["discovery"]["suggested_reading"], [])
                self.assertIn("authorization-negative", context["repo_route"]["verification"])
                self.assertIn("security-authorization-negative-cases", context["capsule"]["required_evidence"])

    def test_customer_isolation_routes_to_existing_negative_checks_without_granting_actions(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        for task in ("aislamiento entre clientes de Core", "aislamiento entre clínicas dentales",
                     "Revisa la separación de datos entre clinicas", "aislamiento de datos entre clientes",
                     "isolation between dental practices", "Check data isolation across clinics",
                     "data separation between customer accounts", "isolation between customers in Core",
                     "Revisa que una clínica no pueda leer los registros de otra clínica",
                     "Revisa el acceso a expedientes de otras clínicas",
                     "¿Cómo restringir el acceso a expedientes de pacientes entre clínicas?",
                     "Limitar el acceso a historiales entre clínicas dentales",
                     "Revisar el acceso a expedientes entre clínicas",
                     "¿Cómo podemos limitar el acceso a los historiales clínicos entre las clínicas?",
                     "Verifica el acceso a registros de pacientes entre clínicas en el portal público",
                     "Revisa el acceso a expedientes entre clínicas a través de la web pública",
                     "How do I restrict access to patient records across clinics?",
                     "Limit access to patient records between clinics",
                     "Review access to patient records across clinics",
                     "Restrict access to medical records between dental practices",
                     "How can we limit access to patient charts across dental clinics?",
                     "Review access to patient records across clinics, not public data",
                     "Check access to patient data between clinics on a public website",
                     "Verify access to patient records across clinics via the public website",
                     "Verify access to patient records across clinics through a public website",
                     "¿Puede una clínica dental ver los datos de otra?",
                     "¿Puede una clínica dental acceder a los registros de otra clínica dental?",
                     "Impedir que una clínica lea los historiales de otra",
                     "La recepcionista no debe ver datos de otra clínica",
                     "¿Puede la recepcionista consultar los registros de pacientes de otra clínica?",
                     "Aislamiento de expedientes por clínica", "Aislamiento de historiales entre clínicas",
                     "Revisa que los historiales queden aislados por clínica",
                     "No revises la agenda; comprueba el aislamiento de datos por clínica dental",
                     "Separación de datos de clínicas dentales",
                     "Aislamiento de inquilinos en Core", "Separación de datos por inquilino en Core",
                     "Keep patient records isolated by clinic",
                     "Verify patient records stay isolated per dental practice",
                     "Can one clinic read another's records?",
                     "Verify a clinic can not access another dental clinic's records",
                     "Can users see patient records from another clinic on a public website?",
                     "Can one clinic access the records of another clinic through our public website?",
                     "¿Puede una clínica consultar los registros de otra clínica a través de la web pública?",
                     "Can anyone see another clinic's patient records on Google Maps?",
                     "Can a clinician see a patient chart from another dental practice?",
                     "Can a dental clinic access the records of another dental clinic?",
                     "Can dental practices access each other's records?",
                     "Prevent one dental clinic from reading another clinic’s records",
                     "Check that one dental practice cannot read another dental practice's patient records",
                     "Review data isolation between clinics for infection control",
                     "Can clinics access each other's records?",
                     "Can one clinic access the records of another clinic?",
                     "Can clinics access records from other clinics?",
                     "Verify a customer cannot read data from another customer",
                     "Verify a clinic cannot read another clinic's records",
                     "Verify that one clinic cannot read another clinic's patient records",
                     "Review the data isolation between clinics in the waiting room dashboard",
                     "Revisa el aislamiento de datos entre clínicas en la pantalla de sala de espera"):
            with self.subTest(task=task):
                descriptor = describe_task(task, EMPTY)
                self.assertTrue({"authorization", "tenant-isolation"}.issubset(descriptor.risks))
                hit = search(index, task, limit=1)[0]
                self.assertEqual(hit["id"], "pat-authorization-privileged-boundaries")
                self.assertEqual(hit.get("matched_rule"), "customer-data-isolation")
                self.assertTrue(descriptor.boundaries["privileged"])
                self.assertNotIn("mutation", descriptor.operations)
                self.assertFalse(descriptor.state["migration"])
                self.assertFalse(descriptor.delivery["production_effect"])
                route = build_repo_route(EMPTY, descriptor)
                self.assertEqual(route["verification"], ["authorization-negative", "cross-tenant-negative"])
                self.assertTrue({"authorization-boundary", "persistence-owner"}.issubset(
                    item["label"] for item in route["unresolved"]))

    def test_customer_isolation_keeps_record_access_in_the_requested_clause(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        for task in ("Do not restrict access to patient records across clinics",
                     "Review the calendar, not access to patient records between clinics",
                     "Translate access to patient records between clinics",
                     "Review access to patient records across clinics as a section title",
                     "Review access to patient records across clinics, not the actual access",
                     "Review access to patient records across clinics. This is a label, not a request",
                     "Review access to patient records across clinics? This is a heading",
                     "Compare access to patient records across clinics in the survey",
                     "Review access to public price lists between dental practices",
                     "Check access to patient records; compare prices across clinics",
                     "No restringir el acceso a expedientes de pacientes entre clínicas",
                     "Revisa la agenda sin evaluar el acceso a expedientes entre clínicas",
                     "Traduce el acceso a historiales entre clínicas",
                     "Revisa el acceso a expedientes entre clínicas como título del manual",
                     "Revisa el acceso a expedientes entre clínicas. Es un encabezado",
                     "Revisar el acceso a registros de precios entre clínicas",
                     "Revisar el acceso a los historiales de una sola clínica"):
            with self.subTest(task=task):
                descriptor = describe_task(task, EMPTY)
                self.assertNotIn("tenant-isolation", descriptor.risks)
                self.assertNotIn("cross-tenant-negative", build_repo_route(EMPTY, descriptor)["verification"])
                self.assertNotIn("customer-data-isolation", [row.get("matched_rule") for row in search(index, task)])

        for task in ("Do not review the calendar; review access to patient records across clinics",
                     "Traduce el aviso; revisa el acceso a expedientes entre clínicas",
                     "¿Cómo restringir el acceso a expedientes de pacientes entre clínicas? Revisa la migración",
                     "Review access to patient records across clinics; do not migrate"):
            with self.subTest(task=task):
                descriptor = describe_task(task, EMPTY)
                checks = build_repo_route(EMPTY, descriptor)["verification"]
                self.assertTrue({"authorization-negative", "cross-tenant-negative"}.issubset(checks))
                self.assertIn("customer-data-isolation", [row.get("matched_rule") for row in search(index, task)])

    def test_customer_isolation_excludes_physical_spacing_and_out_of_scope_reviews(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        for task in ("precio de Agurto", "Library portfolio", "modelo de precios de una clínica",
                     "separación visual entre clínicas dentales", "aislamiento acústico entre clínicas",
                     "separación entre columnas", "aislamiento térmico entre clientes",
                     "No revisar el aislamiento entre clientes de Core", "aislamiento de pacientes en una clínica",
                     "Do not review tenant isolation in Core", "No revisar permisos de los clientes; comparar precios",
                     "Translate 'Can one clinic access the records of another clinic?' into French",
                     "Can clinics access records from other departments?", "Can one clinic read its own patient records?",
                     "aislamiento; clientes",
                     "Revisa el aislamiento respiratorio entre clínicas", "sound isolation between dental practices",
                     "Aislamiento entre clínicas por protocolo de contagios",
                     "Review isolation between dental practices for infection control",
                     "Review isolation between clinics for respiratory infections",
                     "¿Puede una clínica dental ver los datos de otra página?",
                     "¿Puede un usuario ver los expedientes de otra?",
                     "¿Puede una clínica dental consultar sus propios registros?",
                     "Can a dental clinic view data from another section?",
                     "Can a dental clinic see the opening hours of another clinic?",
                     "Comparar datos agregados por clínica dental", "Traslado del historial a otra clínica",
                     "Aislamiento entre inquilinos en viviendas de alquiler",
                     "No compruebes si una clínica dental puede ver los datos de otra",
                     "Do not check whether a dental clinic can access another dental clinic's records",
                     "Traduce «¿Puede una clínica dental ver los datos de otra?»",
                     "Rephrase 'Can a clinician see a patient chart from another dental practice?'",
                     "No hace falta comprobar si una clínica puede ver los datos de otra",
                     "Revisa la agenda, no si una clínica puede ver los historiales de otra clínica",
                     "Can anyone see data from another clinic on Google Maps?",
                     "Can anyone see another clinic's data on Google Maps?",
                     "Can a visitor see another clinic's records in the public price directory?",
                     "Skip review of whether clinics can see records from another clinic",
                     "Do not ask whether a clinician can see a patient chart from another dental practice",
                     "No preguntes si una clínica puede consultar los registros de otra clínica",
                     "Can users read data from another clinic's public website?",
                     "Consultar datos de otra clínica publicados en su web",
                     "Separación de datos de clínicas dentales por columnas",
                     "physical isolation between clinics", "data isolation between tests", "dental isolation techniques",
                     "Review patient isolation between clinics", "aislamiento entre clientes en la sala de espera",
                     "Translate the label 'data isolation between customers' into Spanish",
                     "Review the translation of 'data isolation between customers'",
                     "Check whether 'data isolation between clinics' is translated correctly.",
                     "Revisa la traducción de 'aislamiento entre clientes'",
                     "Review the calendar, not data isolation between clinics",
                     "Fix the calendar without assessing data isolation between clinics",
                     "Do not review isolation between dental practices", "No revisar el aislamiento entre clientes",
                     "Revisa el calendario. No evalúes el aislamiento de datos entre clínicas",
                     "Review data isolation; compare prices between clinics"):
            with self.subTest(task=task):
                self.assertNotIn("tenant-isolation", describe_task(task, EMPTY).risks)
                self.assertNotIn("pat-authorization-privileged-boundaries", [h["id"] for h in search(index, task, limit=1)])
        single = describe_task("Review the permissions for the receptionist at a single clinic", EMPTY)
        self.assertEqual(build_repo_route(EMPTY, single)["verification"], ["authorization-negative"])

    def test_page_transition_reading_respects_task_boundaries_and_shell_owners(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "pat-interaction-continuity"
        for query in ("page transition between routes", "interrupted page transitions",
                      "transition between screens", "page transitions during navigation",
                      "keyboard focus after route transitions", "route changes with reduced motion",
                      "transiciones entre páginas", "transición entre rutas de una web",
                      "animación al cambiar de ruta", "foco después de navegar entre páginas",
                      "page transitions with no animation", "animación entre páginas",
                      "animated route change", "animar el cambio de página",
                      "No revises las transiciones de página; revisa cómo mantener el foco al navegar",
                      "No revises la API; revisa las transiciones de navegación"):
            with self.subTest(query=query):
                hit = search(index, query, limit=1)[0]
                self.assertEqual((hit["id"], hit.get("matched_topic")), (owner, "page-transitions"))
                self.assertNotIn("matched_rule", hit)
        for query in ("transición entre versiones de la ruta de API",
                      "API route transition during a backend migration", "flight route transitions",
                      "transition between routes in the server router", "screen transitions in native iOS",
                      "gateway route transitions for HTTP requests", "route transitions in an internal CRM",
                      "route transition in a logistics planner", "transiciones de ruta del servidor",
                      "route transitions in an authenticated operator console sidebar",
                      "transición entre pantallas de la consola del operador",
                      "landing page hero transitions", "review the page; transition the workflow",
                      "Review the UI without adding page transitions", "Do not review page transitions",
                      "Page transitions in a video editor", "Translate ‘page transitions’",
                      "No revisar las transiciones de página", "traduce «transiciones entre páginas»",
                      "transition between workflow states"):
            with self.subTest(query=query):
                self.assertNotIn("page-transitions", [h.get("matched_topic") for h in search(index, query)])
        for query in ("No revisar las transiciones de página", "traduce «transiciones entre páginas»",
                      "No revises las transiciones entre páginas", "No revises las transiciones de ruta",
                      'Please translate "page transitions"', 'Por favor, traduce "transiciones entre páginas"',
                      "Traduce las palabras «transiciones entre páginas»", "Translate `page transitions`",
                      "transition between workflow states", "Do not review page transitions"):
            with self.subTest(query=query):
                self.assertNotIn(owner, [h["id"] for h in search(index, query)])
        for query, expected in (('Read the sample "do not animate the public website hero" for tone',
                                 "pat-public-marketing-hero-motion"),
                                ('Use the exact heading "No page transitions"', owner)):
            with self.subTest(query=query):
                hits = search(index, query, limit=100)
                self.assertIn(expected, [h["id"] for h in hits])
                self.assertFalse(any("matched_topic" in h for h in hits))
        separate = "Do not review page transitions; review reduced motion in the app"
        self.assertIn(owner, [h["id"] for h in search(index, separate, limit=100)])
        shell = "route transitions in an authenticated operator console sidebar"
        self.assertEqual(search(index, shell, limit=1)[0]["id"], "pat-operator-console-shell-interactions")
        mixed = search(index, "data isolation between clinics; page transitions", limit=2)
        self.assertEqual([r["id"] for r in mixed], ["pat-authorization-privileged-boundaries", owner])
        self.assertEqual(search(index, "landing page hero transitions", limit=1)[0]["id"],
                         "pat-public-marketing-hero-motion")

    def test_public_hero_reading_needs_motion_and_a_public_surface_in_one_clause(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "pat-public-marketing-hero-motion"
        for query in ("movimiento del hero de una web pública", "animación de la portada de una web comercial",
                      "¿Cómo debería moverse el hero de una landing?", "Anima la cabecera de la landing",
                      "rotación de palabras en el hero de una landing", "animate the landing page hero",
                      "How should a client website hero animate?", "public website hero transitions",
                      "review the animated hero on a business website", "marketing hero motion",
                      "«movimiento del hero de una web pública»", '"public marketing hero motion"',
                      "How should the landing page hero animate without autoplay?",
                      "Explica el movimiento del hero de una página pública sin JavaScript",
                      "Anima el hero de una web pública, sin animar las reseñas",
                      "No changes to layout. How should the landing page hero animate?",
                      "marketing hero motion and CRM integration", "motion for a public-facing website hero",
                      "Review the animation of the hero of the public website for the internal QA review",
                      "No edites la web; revisa la animación del hero de la web corporativa"):
            with self.subTest(query=query):
                hit = search(index, query, limit=1)[0]
                self.assertEqual((hit["id"], hit.get("matched_topic")), (owner, "public-hero-motion"))
                self.assertNotIn("matched_rule", hit)
        for query in ("motion in an internal dashboard", "portada de una revista comercial",
                      "animación del hero del CRM interno", "Review the public website; animate the admin hero",
                      "public website. Hero animation in a console", "public website; hero motion",
                      "public marketing hero; animate a notification", "landing page API for a hero animation",
                      "Measure LCP of the hero image on the public website", "reducir movimiento en navegación",
                      "Traduce 'animación del hero de una web pública'", "Translate 'marketing hero motion'",
                      "No animes el hero de la landing", "Do not review hero motion on a client website",
                      "Revisa el hero de una web pública y anima las reseñas",
                      "Review a landing page hero and animate a notification",
                      "Review the brand without animating the landing page hero",
                      "Revisa las reseñas sin animar el hero de la web pública",
                      "Corrige «movimiento del hero de una web pública» como texto del README",
                      "Label ‘marketing hero motion’ for the source file",
                      "Fix `marketing hero motion` in documentation",
                      '"marketing hero motion" is a label, fix the spelling',
                      "animación del hero de una web pública para leer normativa",
                      "public marketing video hero-like animation", "motion of a hero character on a public website",
                      "public website hero animation media controls for embedded instructional video",
                      "public website hero padding", "review a marketing video", "un héroe de película"):
            with self.subTest(query=query):
                self.assertFalse(any("matched_topic" in h for h in search(index, query)))
        for query in ("hero motion in an authenticated clinical dashboard", "clinical video pause controls",
                      "public marketing video controls", "Do not animate the landing page hero",
                      "No revises la animación del hero de la web pública"):
            with self.subTest(query=query):
                self.assertNotIn(owner, [h["id"] for h in search(index, query, limit=100)])
        mixed = search(index, "data isolation between clinics; animate the landing page hero", limit=2)
        self.assertEqual([h["id"] for h in mixed], ["pat-authorization-privileged-boundaries", owner])
        self.assertEqual(search(index, owner, limit=1)[0]["id"], owner)

    def test_public_hero_reading_uses_selected_snapshot_without_changing_lexical_scores(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "pat-public-marketing-hero-motion"
        query = "movimiento del hero de una web pública"
        live = search(index, query, limit=1)[0]
        self.assertEqual(live["id"], owner)
        self.assertNotIn("marketing-hero-change", describe_task(query, EMPTY).archetypes)
        spanish = search(index, "animación de la portada de una página pública", limit=1)[0]
        self.assertEqual((spanish["matched_terms"], spanish["score"], spanish["method"]), ([], 0, "topic-query"))
        controls = ("video pause controls", "hero", "compare editorial hero and public landing animations",
                    "reduced motion navigation", "precio de Agurto", "Library portfolio")
        before = [search(index, q) for q in controls]
        self.assertNotIn("matched_topic", search(index, query, historical=True)[0])
        index["topics"] = [t for t in index["topics"] if t["id"] != "public-hero-motion"]
        self.assertEqual([search(index, q) for q in controls], before)
        lexical = next(h for h in search(index, query, limit=100) if h["id"] == owner)
        self.assertEqual(lexical, {k: v for k, v in live.items() if k != "matched_topic"})
        self.assertNotEqual(search(index, query, limit=1)[0]["id"], owner)

    def test_permission_review_finds_the_authorization_pattern_without_adding_isolation(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "pat-authorization-privileged-boundaries"
        for task in (
            "Revisa los permisos", "Revisa los permisos de acceso de una cuenta de cliente",
            "Comprueba los permisos del rol", "Review the access permissions of a customer account",
            "Check role permissions", "Review the user permissions in Core",
            "Review role permissions of a customer account", "Revisa los permisos del cliente",
            "Review permissions, do not check the migration",
            "No compruebes la migración; revisa los permisos",
        ):
            with self.subTest(task=task):
                hit = search(index, task, limit=1)[0]
                self.assertEqual((hit["id"], hit.get("matched_topic")), (owner, "permission-review"))
                self.assertNotIn("matched_rule", hit)
                self.assertEqual(build_repo_route(EMPTY, describe_task(task, EMPTY))["verification"],
                                 ["authorization-negative"])

    def test_permission_review_hint_preserves_other_sources_and_history(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        previous = dict(index, topics=[t for t in index["topics"] if t["id"] != "permission-review"])
        for task in (
            "Request permission to deploy to Vercel", "Check permission to create a database branch",
            "Review chmod permissions on the deployment script", "Revisa los permisos del navegador",
            "Review permissions in docs/access-policy.md", "Review permissions.md", "Check token permissions",
            "Revisa los permisos del cliente para tratar sus datos personales",
            "No revises los permisos", "Do not check permissions", 'Translate "Review permissions" into Spanish',
            "Review permissions; do not check permissions", "Review permissions; review the migration",
            "Review permissions; check cross-tenant access to patient records",
            "Revisa la migración, no compruebes los permisos", "Agurto pricing", "Library portfolio",
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task), search(previous, task))
        for task in ("Revisa los permisos", "Review the access permissions of a customer account"):
            self.assertEqual(search(index, task, historical=True), search(previous, task, historical=True))

    def test_memory_digest_comparisons_find_the_guide_without_displacing_performance(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        for task in (
            "What is the difference between --sha256 and --document-sha256 in Memory?",
            "How do I choose between --document-sha256 and --sha256 in Memory?",
            "What is the difference between the file digest and the document digest in Memory?",
            "How do I pin an existing Memory artifact?",
            "¿Cuál es la diferencia entre --sha256 y --document-sha256 en Memory?",
            "¿Cómo consultar un documento por su huella en MelodIQ Memory?",
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task, limit=1)[0]["id"], "ref-melodiq-memory")
        self.assertEqual(search(index, "Estimate memory consumption for --sha256", limit=1)[0]["id"],
                         "pat-performance-budgeting")

    def test_memory_digest_option_pairs_only_prioritize_direct_current_comparisons(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        topic = "memory-digest-options"
        previous = dict(index, topics=[t for t in index["topics"] if t["id"] != topic])
        comparisons = (
            "Do --sha256 and --document-sha256 take the same value?",
            "¿Cuándo uso --sha256 y cuándo --document-sha256?",
            "¿Se usa el mismo valor para --document-sha256 y --sha256?",
            "What does --sha256 do compared to --document-sha256?",
            "Which should I use, --sha256 or --document-sha256?",
            "¿En qué se diferencian --document-sha256 y --sha256?",
            "¿Qué cambia si uso --sha256 en vez de --document-sha256?",
            "--document-sha256 vs --sha256",
        )
        for task in comparisons:
            with self.subTest(task=task):
                hit = search(index, task, limit=1)[0]
                self.assertEqual((hit["id"], hit.get("matched_topic")), ("ref-melodiq-memory", topic))
                self.assertNotIn("matched_rule", hit)
                self.assertEqual(search(index, task, historical=True), search(previous, task, historical=True))

        for task in (
            "Compare --sha256 and --sha256", "Compare --document-sha256 and --document-sha256",
            "Compare --sha256 and --document-sha256-extra", "Compare --sha256 and --document-sha256 in Memory Bank",
            "Estimate memory consumption for --sha256", "Update the parser for --sha256 and --document-sha256",
            "No compares --sha256 y --document-sha256", 'Translate "Compare --sha256 and --document-sha256"',
            "Compare --sha256 and --document-sha256; check permissions",
            "Revisa el aislamiento entre clínicas. Compara --document-sha256 y --sha256",
            "Compare --sha256 and --document-sha256 but deploy the app",
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task), search(previous, task))

    def test_memory_time_questions_find_the_local_reference(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        for task in (
            "Memory --known-at", "¿Qué es --known-at en Memory?",
            "¿Cuál es la diferencia entre --as-of y --known-at en Memory?",
            "Memory trace --known-at 2026-01-03", "How does --effective-at work in Memory sync?",
            "Which date does Memory use for withdrawal?", "¿Qué fecha usa Memory para retirar una fuente?",
            "How do I schedule a source withdrawal in Memory?", "Which cutoff is used for Memory trace?",
            "What did MelodIQ Memory know on 2026-02-01?", "¿Cómo puedo ver lo que sabía Memory ayer?",
            "How do I query Memory as of yesterday?", "Can Memory show what was known at the time?",
            "¿Puedo buscar en Memory lo que se sabía ayer?", "¿Cómo consulto lo que Memory sabía el lunes?",
            "¿Qué fecha toma Memory si no indico --effective-at?", "Fecha de corte de las consultas de Memory",
            "Does Memory support as-of queries?", "What is the effective date of a withdrawal in Memory?",
            "¿En qué se distinguen --known-at y --as-of en MelodIQ Memory?", "Memory withdrawal date",
            "What did Memory know at the start of the week?", "¿Qué sabía Memory hace dos días?",
            "Memory --known-at; do not modify the database",
        ):
            with self.subTest(task=task):
                hit = search(index, task, limit=1)[0]
                self.assertEqual((hit["id"], hit.get("matched_topic")), ("ref-melodiq-memory", "memory-time-cutoffs"))
                self.assertNotIn("matched_rule", hit)

    def test_memory_time_hint_preserves_other_sources_and_history(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        previous = dict(index, topics=[t for t in index["topics"] if t["id"] != "memory-time-cutoffs"])
        for task in (
            "--known-at", "Cognition impact referencing Memory --as-of", "Memory --known-atom",
            "How do I use --as-of in my in-memory database?", "Review CPU and memory as of Friday",
            "What did my memory know yesterday?", "When is my withdrawal date in Memory Bank?",
            "Compare memory use and the withdrawal date for a product", "Fecha de retirada de efectivo en Memory",
            "What version of Memory introduced --as-of?", "¿Quién puede usar --known-at en Memory?",
            "Memory --known-at documentation in a UI tooltip", "Update Memory --as-of in the CLI",
            "Añade la opción --known-at a Memory", "Refactor the parser for Memory --effective-at",
            "¿Cuántos bytes admite Memory --known-at?", "Query as of timestamp on a memory table in SQL Server",
            "What did memory know after a concussion?", "What did Memory know about the database release?",
            "Do I need admin access to use --known-at in Memory?", "When was --known-at added to Memory?",
            "Memory --known-at docs", "Estimate memory cost for --effective-at", "Memory --known-at in JavaScript",
            "¿Cuánto cobra Agurto?", "Library portfolio", "Memory --as-of. Review the migration.",
            "Memory alternatives; what does --as-of mean?", "Review permissions; Memory --known-at",
            "Memory --as-of and cross-tenant access to patient records",
            "No expliques Memory --known-at", "Ignore Memory --as-of", "Translate Memory --as-of into German",
            'Review "Memory --known-at" in the heading', "Does the CLI use --known-at without Memory?",
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task), search(previous, task))
        for task in ("Memory --known-at", "¿Qué fecha usa Memory para retirar una fuente?"):
            self.assertEqual(search(index, task, historical=True), search(previous, task, historical=True))

    def test_cognition_database_waits_find_the_runtime_reference(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        for task in (
            "How does Cognition handle a SQLite lock?", "How does Cognition handle a locked database?",
            "Does Cognition retry after SQLITE_BUSY?", "What happens if Cognition cannot open --db?",
            "Does Cognition change the SQLite timeout on shared readers?",
            "Cognition retries when a Memory database is busy", "Cognition ABSTAINED time_budget",
            "¿Qué ocurre si Cognition no puede abrir la base de datos?",
            "¿Por qué Cognition no pudo abrir la base de datos de Memory?",
            "¿Puede Cognition reintentar la lectura de la base de datos?",
            "Why does Cognition return UNAVAILABLE when reading Memory?",
            "¿Qué hace Cognition si otra escritura bloquea la base?",
            "¿Cuánto espera Cognition por el bloqueo de la base de datos?",
            "¿Por qué Cognition devuelve UNAVAILABLE al leer la base de Memory?",
            "¿Cómo afecta un bloqueo al presupuesto de Cognition?",
            "¿Se restaura el tiempo de espera del bloqueo al terminar Cognition?",
            "Cognition y los reintentos de SQLite", "Cognition SQLite timeout; do not change the database",
        ):
            with self.subTest(task=task):
                hit = search(index, task, limit=1)[0]
                self.assertEqual((hit["id"], hit.get("matched_topic")),
                                 ("ref-melodiq-cognition", "cognition-database-waits"))
                self.assertNotIn("matched_rule", hit)

    def test_cognition_database_hint_preserves_other_tasks_and_history(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        previous = dict(index, topics=[t for t in index["topics"] if t["id"] != "cognition-database-waits"])
        for task in (
            "SQLite busy_timeout", "¿Por qué no puedo abrir la base de Memory?", "Cognition Core UNAVAILABLE",
            "Cognition network timeout", "Cognition token budget", "Cognition y el bloqueo de la cuenta",
            "Cognition SQLite transaction integrity", "Cognition alternatives; SQLite is busy",
            "Do not check Cognition SQLite locks", "No revises el bloqueo de SQLite en Cognition",
            "Translate Cognition SQLite timeout", "Traduce el texto «Cognition SQLITE_BUSY»",
            "How does SQLite set busy_timeout without Cognition?", "Review permissions; Cognition SQLite timeout",
            "Cognition SQLite timeout; review the migration", "Cognition SQLite locks without changing permissions",
            "Cognition SQLite timeout and cross-tenant access to patient records",
            "Security review for Cognition's database lock protocol", "Cognition simulation time budget",
            "Audita la seguridad del bloqueo de SQLite en Cognition", "Cognition SQLite lock, discuss pricing",
            "When SQLite is locked, does Cognition retry?", "Cognition SQLite timeout. Review pricing.",
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task), search(previous, task))
        for task in ("Cognition SQLite timeout", "¿Cuánto espera Cognition por el bloqueo de la base de datos?"):
            self.assertEqual(search(index, task, historical=True), search(previous, task, historical=True))

    def test_customer_isolation_search_prefers_the_boundary_for_explicit_data_questions(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "pat-authorization-privileged-boundaries"
        for query in ("aislamiento de datos entre clínicas", "separación de datos entre clínicas",
                      "separación de datos entre clientes", "acceso a expedientes de otras clínicas",
                      "data isolation between dental practices", "data separation between customer accounts",
                      "isolation between customers in Core", "clinic data isolation",
                      "Can clinics access each other's records?", "aislamiento clientes Core", "separación datos clínicas",
                      "tenant isolation in Core", "aislamiento entre tenants", "cross-tenant access",
                      "How to prevent cross-tenant access?", "permisos de clientes",
                      "separación visual entre clínicas; revisa el aislamiento entre clientes",
                      "Do not review physical isolation; check customer data separation"):
            with self.subTest(query=query):
                self.assertEqual(search(index, query, limit=1)[0]["id"], owner)
        for query in ("dental clinic pricing", "precios de una clínica", "customer pricing", "dental practices",
                      "copia de seguridad de datos"):
            with self.subTest(query=query):
                self.assertNotIn(owner, [hit["id"] for hit in search(index, query, limit=1)])

    def test_customer_isolation_priority_uses_the_selected_index_and_retains_lexical_evidence(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "pat-authorization-privileged-boundaries"
        query = "isolation between dental practices"
        hit = search(index, query, limit=1)[0]
        self.assertEqual(hit["id"], owner)
        self.assertEqual(hit["matched_terms"], ["isolation"])
        historical = search(index, query, historical=True, limit=100)
        self.assertNotIn("matched_rule", next(row for row in historical if row["id"] == owner))
        spanish = search(index, "Revisa que una clínica no pueda leer los registros de otra clínica", limit=1)[0]
        self.assertEqual((spanish["id"], spanish["score"], spanish["matched_terms"]), (owner, 0, []))
        self.assertEqual(spanish["method"], "clause-rule")
        shortcut = search(index, "separación datos clínicas", limit=1)[0]
        self.assertEqual((shortcut["id"], shortcut["method"], shortcut["score"]), (owner, "topic-keywords", 0))
        mixed = search(index, "isolation between dental practices; reduced motion navigation", limit=2)
        self.assertEqual([row["id"] for row in mixed], [owner, "pat-interaction-continuity"])
        self.assertEqual(search(index, owner.upper(), limit=1)[0]["id"], owner)
        self.assertNotIn(owner, [r["id"] for r in search(index, "separación entre columnas")])
        self.assertIn(owner, [r["id"] for r in search(index, "separación entre columnas", historical=True)])
        self.assertIn(owner, [r["id"] for r in search(index, "separación de permisos entre roles")])
        rule = next(row for row in index["nodes"] if row["id"] == "rule:customer-data-isolation")
        rule["condition"] = {"text": "synthetic retrieval"}
        fallback = next(row for row in search(index, query, limit=100) if row["id"] == owner)
        self.assertNotIn("matched_rule", fallback)
        self.assertEqual(fallback["score"], hit["score"])
        self.assertEqual(search(index, "synthetic retrieval", limit=1)[0]["id"], owner)

    def test_unmatched_product_questions_point_to_root_instructions_without_copying_them(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "examples").mkdir()
            (root / "examples" / "AGENTS.md").write_text("Example only")
            (root / "ÁGENTS.md").write_text("Different filename")
            before = profile_repo(root)
            (root / "AGENTS.md").write_text("Confidential instructions")
            profile = profile_repo(root)
            for task in ("precios de la tienda", "Library portfolio authority"):
                with self.subTest(task=task):
                    original = describe_task(task, before)
                    self.assertFalse(build_repo_route(before, original)["inspect_first"])
                    descriptor = describe_task(task, profile)
                    route = build_repo_route(profile, descriptor)
                    self.assertEqual(route["inspect_first"], ["repository-instructions"])
                    self.assertEqual(route["resolved"], {"repository-instructions": ["AGENTS.md"]})
                    self.assertEqual(descriptor.risks, original.risks)
                    self.assertEqual(descriptor.archetypes, original.archetypes)
                    self.assertNotIn("Confidential", json.dumps([profile, route]))

    def test_root_instructions_preserve_existing_routes_and_unresolved_boundaries(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            profile = profile_repo(root)
            task = "Rediseña la UI y migra el esquema con permisos"
            original = build_repo_route(profile, describe_task(task, profile))
            self.assertTrue(original["unresolved"])
            (root / "AGENTS.override.md").write_text("Local override")
            updated = profile_repo(root)
            self.assertEqual(build_repo_route(updated, describe_task(task, updated)), original)
            route = build_repo_route(updated, describe_task("catálogo local", updated))
            self.assertEqual(route["resolved"], {"repository-instructions": ["AGENTS.override.md"]})
            (root / "AGENTS.md").write_text("Default instructions")
            both = profile_repo(root)
            question = describe_task("catálogo local", both)
            self.assertEqual(build_repo_route(both, question)["resolved"]["repository-instructions"],
                             ["AGENTS.override.md", "AGENTS.md"])
            config = root / ".engineering/context.json"
            config.parent.mkdir()
            config.write_text(json.dumps({"landmarks": {"repository-instructions": []}}))
            self.assertFalse(build_repo_route(profile_repo(root), question)["inspect_first"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX named pipe")
    def test_root_instructions_ignore_named_pipes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            os.mkfifo(root / "AGENTS.md")
            profile = profile_repo(root)
            self.assertFalse(build_repo_route(profile, describe_task("catálogo local", profile))["inspect_first"])

    def test_root_instructions_ignore_external_symlinks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            root.mkdir()
            external = root.parent / "outside.md"
            external.write_text("External instructions")
            try:
                (root / "AGENTS.md").symlink_to(external)
            except OSError as exc:
                self.skipTest(f"File symlinks unavailable: {exc}")
            profile = profile_repo(root)
            self.assertFalse(build_repo_route(profile, describe_task("catálogo local", profile))["inspect_first"])

    def test_questions_and_log_review_are_not_release_or_modify(self):
        for task in ("How to build and deploy to production?", "Inspect build and deployment logs",
                     "Explain how to build and deploy to production",
                     "Explica cómo construir y desplegar en producción",
                     "How to build, deploy and monitor production?"):
            with self.subTest(task=task):
                d = describe_task(task, EMPTY)
                self.assertNotIn("modify", d.intent)
                self.assertNotIn("production-release", d.archetypes)
                self.assertFalse(d.delivery["production_effect"])
        d = describe_task("Review X, then deploy Y", EMPTY)
        self.assertIn("modify", d.intent)
        self.assertIn("production-release", d.archetypes)

    def test_coordinated_negation_keeps_both_actions_prohibited(self):
        for task in ("Do not deploy and migrate the database", "Please do not deploy and migrate the database",
                     "Por favor, no despliegues y migres la base de datos"):
            with self.subTest(task=task):
                d = describe_task(task, EMPTY)
                self.assertNotIn("modify", d.intent)
                self.assertNotIn("migration", d.operations)
                self.assertFalse(d.delivery["production_effect"])
        d = describe_task("No migres; corrige permisos", EMPTY)
        self.assertNotIn("migration", d.operations)
        self.assertIn("modify", d.intent)
        self.assertIn("authorization", d.risks)

    def test_landmarks_resolve_real_case_sensitive_filenames(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in ("AGENTS.md", "Dockerfile", "Makefile", "src/auth.ts"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("content")
            landmarks = profile_repo(root)["detected"]["landmarks"]
            for label, name in (("agent-configuration", "AGENTS.md"), ("release-config", "Dockerfile"),
                                ("verification", "Makefile"), ("authorization-boundary", "src/auth.ts")):
                with self.subTest(label=label):
                    self.assertIn(name, landmarks[label])

    def test_negated_migration_is_not_a_migration(self):
        for task in ("No cambies el schema ni hagas migrations", "Do not migrate the database", "No migres la base de datos; revisa la UI"):
            with self.subTest(task=task):
                d = describe_task(task, EMPTY)
                self.assertNotIn("schema-change", d.archetypes)
                self.assertNotIn("migration", d.operations)
                self.assertNotIn("modify", d.intent)

    def test_negated_check_requests_do_not_supply_positive_evidence(self):
        from automation.engineering_context.discovery import build_discovery, search
        from automation.engineering_context.discovery_rules import positive_text

        index = build_discovery(ROOT)
        for task in (
            "Do not check the migration", "Don't check the columns in a report",
            "Don’t check the database schema", "Never check the migration",
            "No compruebes la migración", "Por favor, no compruebes las columnas del informe",
            "Do not check, please, data separation across clinics",
            "No compruebes, por favor, el aislamiento de datos entre clínicas",
            "Please, do not check tenant isolation", "No comprueben los permisos de clientes",
            "Do not check cross-tenant access",
        ):
            with self.subTest(task=task):
                self.assertEqual(positive_text(task), "")
                self.assertEqual(build_repo_route(EMPTY, describe_task(task, EMPTY))["verification"], [])
                self.assertFalse(any("matched_rule" in hit for hit in search(index, task)))

        auth = ["authorization-negative", "cross-tenant-negative"]
        migration = ["migration-validation"]
        for task, expected in (
            ("Do not check the migration; verify cross-tenant access", auth),
            ("No compruebes la migración; revisa el aislamiento de datos entre clínicas", auth),
            ("Do not check the migration, check cross-tenant access", auth),
            ("No compruebes la migración. Comprueba el aislamiento de datos entre clínicas", auth),
            ("Review the migration; do not check cross-tenant access", migration),
            ("Do not check permissions, check the migration", migration),
            ("No compruebes los permisos, comprueba la migración", migration),
            ("Do not check permissions. Add a status column", migration),
            ("Do not check the column headers in a report; verify cross-tenant access", auth),
            ("Comprueba que una clínica no pueda leer los expedientes de otra", auth),
        ):
            with self.subTest(task=task):
                self.assertEqual(build_repo_route(EMPTY, describe_task(task, EMPTY))["verification"], expected)

        mixed = "Review the column order in a report; do not check, please, data separation across clinics"
        self.assertEqual(search(index, mixed, limit=1)[0]["id"], "std-ui-ux-quality-baseline")

    def test_trailing_check_exclusion_after_a_review_matches_a_separate_request(self):
        from automation.engineering_context.discovery import build_discovery, search
        from automation.engineering_context.discovery_rules import positive_text

        index = build_discovery(ROOT)
        auth = "pat-authorization-privileged-boundaries"
        data = "std-architecture-data-integrity-baseline"
        ui = "std-ui-ux-quality-baseline"
        for review, exclusion, owner in (
            ("Review the migration", "do not check cross-tenant access", data),
            ("Revisa la migración", "no compruebes los permisos", data),
            ("Please, review the SQL migration", "don’t check tenant isolation", data),
            ("Please, review the PostgreSQL migration diff", "do not check permissions.", data),
            ("Verify the PostgreSQL schema", "do not check permissions", data),
            ("Revisa la migración de la base de datos", "no compruebes los permisos", data),
            ("Revisa el esquema de PostgreSQL", "no compruebes los permisos", data),
            ("Review the column order in a report", "never check the migration", ui),
            ("Revisa los encabezados de las columnas del informe", "no compruebes la migración", ui),
            ("Verify cross-tenant access", "do not check the migration", auth),
            ("Revisa el aislamiento de datos entre clínicas", "no compruebes la migración", auth),
        ):
            task = f"{review}, {exclusion}"
            with self.subTest(task=task):
                self.assertEqual(positive_text(task), positive_text(f"{review}; {exclusion}"))
                route = build_repo_route(EMPTY, describe_task(task, EMPTY))
                expected = build_repo_route(EMPTY, describe_task(review, EMPTY))
                self.assertEqual(route["verification"], expected["verification"])
                self.assertEqual(search(index, task, limit=1)[0]["id"], owner)

    def test_trailing_check_keeps_changed_paths_and_ambiguous_evidence(self):
        for task, paths, required in (
            ("Review the migration, do not check permissions", ("src/authz.ts",), "authorization-negative"),
            ("Verify cross-tenant access, do not check the migration", ("db/migrations/001.sql",), "migration-validation"),
            ("Review the migration, do not check permissions, add a column", (), "authorization-negative"),
            ("Apply the migration, do not check permissions", (), "authorization-negative"),
            ("Do not check permissions, review the migration, do not check cross-tenant access", (), "cross-tenant-negative"),
            ("Review the migration; review the SQL schema, do not check permissions", (), "authorization-negative"),
            ("Review the migration, do not check\n cross-tenant access", (), "cross-tenant-negative"),
            ("Review the migration, do not check permissions before deploying", (), "authorization-negative"),
            ("Revisa la migración, no compruebes los permisos ni cambies el esquema", (), "authorization-negative"),
            ("Review the migration, do not check out the migration branch", (), "migration-validation"),
        ):
            with self.subTest(task=task):
                self.assertIn(required, build_repo_route(EMPTY, describe_task(task, EMPTY, paths))["verification"])
        task = "Review how to deploy, do not check permissions, deploy to production"
        self.assertFalse(describe_task(task, EMPTY).delivery["production_effect"])

    def test_negated_check_requests_keep_independent_evidence(self):
        from automation.engineering_context.discovery_rules import positive_text

        for task in (
            "No CHECK constraint on the database schema", "Add a CHECK constraint to the schema",
            "Do not check in a migration", "Do not check out the migration branch",
            "Do not check-in the migration", "Sin comprobante de la migración",
            "Do not check permissions before deploying to production",
            "No compruebes los permisos antes de aplicar la migración",
            "Do not check tenant isolation before adding a column",
        ):
            with self.subTest(task=task):
                self.assertEqual(positive_text(task), task)

        for task, paths, required in (
            ("Do not check the migration", ("db/migrations/001.sql",), "migration-validation"),
            ("No compruebes los permisos", ("src/authz.ts",), "authorization-negative"),
            ("Do not check permissions, deploy to production", (), "authorization-negative"),
            ("Do not check permissions; deploy to production", (), "authorization-negative"),
            ("No compruebes los permisos; despliega a producción", (), "authorization-negative"),
            ("Release the API; do not check tenant isolation", (), "cross-tenant-negative"),
            ("Do not check the migration; publica la versión", (), "migration-validation"),
            ("Do not check permissions; check those for the CRM", (), "authorization-negative"),
            ("No compruebes los permisos, comprueba los del CRM", (), "authorization-negative"),
            ("Do not check the migration; review its rollback plan", (), "migration-validation"),
            ("No compruebes la migración; revisa su reversión", (), "migration-validation"),
            ("Do not check permissions, migrate the PostgreSQL database", (), "migration-validation"),
            ("No compruebes los permisos, añade una columna", (), "migration-validation"),
        ):
            with self.subTest(task=task):
                route = build_repo_route(EMPTY, describe_task(task, EMPTY, paths))
                self.assertIn(required, route["verification"])

        for task in (
            "Do not check permissions, add a status column, or change the schema",
            "No compruebes los permisos, añade una columna, ni cambies el esquema",
            "Do not check data separation across clinics, check the columns in a report, or update UI copy",
            "No compruebes los permisos, verifica el aislamiento de datos entre clínicas ni comprueba la migración",
        ):
            with self.subTest(task=task):
                self.assertEqual(positive_text(task), task)
                self.assertFalse(describe_task(task, EMPTY).intent)

    def test_spanish_and_english_migrations_have_equivalent_safeguards(self):
        for task in ("Migrar base de datos", "Añade una columna al esquema", "Migrate database", "Add a schema column"):
            with self.subTest(task=task):
                d = describe_task(task, EMPTY)
                self.assertIn("schema-change", d.archetypes)
                self.assertIn("data-loss", d.risks)
                self.assertTrue(d.state["migration"])

    def test_visual_columns_do_not_request_migration_checks(self):
        for task in (
            "separación entre columnas", "separación visual entre columnas de la tabla",
            "Ajusta el espacio entre las columnas de la cuadrícula",
            "Ajusta el ancho de las columnas en la interfaz", "Diseño de dos columnas en móvil",
            "Alinea las columnas del informe en PDF", "Adjust spacing between grid columns",
            "Adjust column spacing and column gap in the grid", "Adjust the column gap on mobile",
            "Adjust the CSS grid column gap", "Resize the columns in the UI",
            "Review column spacing", "Check the column gap on mobile",
            "Two-column responsive layout", "Align the columns in the PDF",
            "Adjust the column width of this HTML table", "No migres la base de datos; ajusta el espacio entre columnas",
        ):
            with self.subTest(task=task):
                descriptor = describe_task(task, EMPTY, ("src/layout.css",))
                self.assertNotIn("schema-change", descriptor.archetypes)
                self.assertNotIn("migration", descriptor.operations)
                self.assertNotIn("data-loss", descriptor.risks)
                self.assertFalse(descriptor.state["migration"])
                self.assertNotIn("migration-validation", build_repo_route(EMPTY, descriptor)["verification"])

    def test_report_columns_do_not_imply_a_schema_change(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "std-ui-ux-quality-baseline"
        for task in (
            "separación de datos por columnas en la tabla de clínicas",
            "Review data separation by columns in a clinic report",
            "Revisa la separación de datos por columnas en el informe de ventas",
            "Review data separation by columns in a report table",
            "¿Cómo se separan los datos por columnas en el informe?",
            "Review how data is separated by columns in the report",
            "Revisa los encabezados de las columnas del informe",
            "Review the column order in the report",
            "Check the column headers in a sales report",
            "Check the column headers in the report table",
            "Review the columns in the report",
            "Separación de datos por columnas en una tabla HTML",
            "No migres la base de datos; revisa la separación de datos por columnas en el informe",
        ):
            with self.subTest(task=task):
                descriptor = describe_task(task, EMPTY)
                route = build_repo_route(EMPTY, descriptor)
                self.assertNotIn("schema-change", descriptor.archetypes)
                self.assertNotIn("migration", descriptor.operations)
                self.assertFalse({"data-loss", "compatibility"}.intersection(descriptor.risks))
                self.assertFalse(descriptor.state["migration"])
                self.assertFalse(descriptor.state["durable_change"])
                self.assertNotIn("migrations", route["inspect_first"])
                self.assertNotIn("migration-validation", route["verification"])
                first = search(index, task, limit=1)[0]
                self.assertEqual((first["id"], first.get("matched_topic")), (owner, "report-columns"))

        for task in (
            "Aislamiento de datos entre clínicas; separación de datos por columnas en la tabla de clínicas",
            "Review data separation by columns in a clinic report; check cross-tenant access",
            "Review the columns in the report; check cross-tenant access to patient records",
            "Verify cross-tenant access in Core; review the columns in the report",
            "Review tenant isolation in Core; check the column headers in a sales report",
        ):
            with self.subTest(task=task):
                route = build_repo_route(EMPTY, describe_task(task, EMPTY))
                self.assertEqual(route["verification"], ["authorization-negative", "cross-tenant-negative"])
                self.assertEqual([hit["id"] for hit in search(index, task, limit=2)],
                                 ["pat-authorization-privileged-boundaries", owner])

        for task in (
            "Review the column order in the report; review the migration",
            "PostgreSQL migration with concurrent index; check the column headers in a sales report",
            "Review the column order in the report; update the database schema",
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task, limit=1)[0]["id"], "std-architecture-data-integrity-baseline")

    def test_report_column_suggestions_are_limited_to_current_presentation_questions(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        for task in (
            "Translate 'Review the column headers in the report'",
            "Traduce los encabezados de las columnas del informe",
            "No revises la separación de datos por columnas en el informe",
            "Do not review the column order in a report",
            "Do not review, please, the column headings in the clinic report",
            "Do not review the following, column headers in a clinic report",
            "No revises, por favor, los encabezados de las columnas del informe; revisa la autenticación",
            "Review data separation by columns in a database report",
            "Review the column type in the report",
            "Review HTTP headers in the report",
            "Column headers in the exported CSV report",
            "Review the column order in the export file before seeing the report",
            "Review data separation by columns in the response payload for the report",
            "Review the column headers in the spreadsheet report",
            "Review data separation across clinics by columns in a clinic report",
            "Add a status column to the reports table",
            "Separa los datos por columnas en la tabla de clínicas",
            "Revisa el orden de las columnas del informe y cambia su tipo a INT",
            "Review data separation by columns in a clinic report and delete the legacy column",
            "Report the schema change; review column order",
            "Review isolation across clinics",
        ):
            with self.subTest(task=task):
                self.assertFalse(any(hit.get("matched_topic") == "report-columns" for hit in search(index, task)))
        history = search(index, "Review the column headers in the report", historical=True)
        self.assertFalse(any(hit.get("matched_topic") == "report-columns" for hit in history))

        # A pinned index owns the exemption. Current checkout rules cannot
        # override a different snapshot's schema decision.
        query = "Review the column headers in the report"
        rule = next(row for row in index["nodes"] if row["id"] == "rule:schema-change")
        rule["condition"] = {"text": "column"}
        self.assertFalse(any(hit.get("matched_topic") == "report-columns" for hit in search(index, query)))
        index["nodes"].remove(rule)
        with self.assertRaisesRegex(ValueError, "missing discovery clause rule: schema-change"):
            search(index, query)

    def test_editorial_indexes_and_example_text_are_not_sql_operations(self):
        for task in (
            "Add an index to the report", "Añade un índice al informe",
            "Actualiza el tipo de retorno a int en Python", "Alter table of contents",
            "Document ALTER TABLE reports ALTER unit TYPE INT",
            "Show how to create a unique index on orders (id)",
            "Review the columns in the report; do not add a unique index on orders (id)",
        ):
            with self.subTest(task=task):
                self.assertFalse(describe_task(task, EMPTY).state["migration"])

    def test_visual_column_exceptions_preserve_durable_changes(self):
        for task, paths in (
            ("Drop the legacy column", ()),
            ("Elimina la columna antigua", ()),
            ("ALTER TABLE items ADD COLUMN width integer", ()),
            ("Add column gap to orders", ()),
            ("Add the column gap to the orders table", ()),
            ("Make column spacing nullable in orders", ()),
            ("Set the default for column layout to 'compact' in orders", ()),
            ("COMMENT ON COLUMN layout.width IS 'Display width'", ()),
            ("ADD COLUMN width INTEGER DEFAULT 0 in UI", ()),
            ("CHANGE COLUMN width height INTEGER on mobile", ()),
            ("Increase column width from CHAR(16) to CHAR(32) for the mobile app", ()),
            ("Adjust column width in the UI and change its type to BIGINT", ()),
            ("Ajusta el ancho de las columnas en la interfaz y cambia el tipo a INT", ()),
            ("Reduce the column width in PostgreSQL", ()),
            ("Ajusta el ancho de las columnas en la base de datos", ()),
            ("Adjust grid column spacing and drop the legacy column", ()),
            ("Ajusta la separación entre columnas y elimina la columna antigua", ()),
            ("Adjust column spacing and backfill the owner column", ()),
            ("Spacing between columns; review the migration", ()),
            ("Ajusta el espacio entre columnas", ("db/migrations/001.sql",)),
            ("Adjust column spacing", ("prisma/schema.prisma",)),
            ("Review data separation by columns", ()),
            ("Separación de datos por columnas en la base de datos", ()),
            ("Separa los datos por columnas en la tabla de clínicas", ()),
            ("Review data separation by columns in a PostgreSQL report", ()),
            ("Review the column type in the report", ()),
            ("Add a status column to the reports table", ()),
            ("Review the columns in the report and drop the legacy column", ()),
            ("Review the columns in the report and add an index on orders (id)", ()),
            ("Review data separation by columns in a report; ALTER TABLE reports ALTER unit TYPE INT", ()),
            ("ALTER TABLE public.reports ALTER unit SET DATA TYPE numeric(10,2)", ()),
            ('CREATE UNIQUE INDEX orders_key ON public."orders" (id, unit)', ()),
            ("Review the columns in the report; CREATE INDEX CONCURRENTLY idx_orders ON orders (id)", ()),
            ("Review the columns in the report; CREATE INDEX idx_orders ON orders (id DESC)", ()),
            ("Review the columns in the report; CREATE UNIQUE INDEX idx_orders ON orders (id) WHERE active", ()),
            ("Review the columns in the report; ALTER TABLE IF EXISTS reports ALTER unit TYPE INT", ()),
            ("Review the columns in the report; ALTER TABLE ONLY reports DROP unit", ()),
            ("Review the columns in the report; ALTER TABLE reports RENAME unit TO quantity", ()),
            ("Revisa las columnas del informe y actualiza el tipo de la columna unit a INT", ()),
            ("Revisa el orden de las columnas del informe y cambia su tipo a BIGINT", ()),
            ("Review data separation by columns in a clinic report; review the migration", ()),
            ("Revisa los encabezados de las columnas del informe", ("db/migrations/001.sql",)),
            ("Review the column order in the report", ("prisma/schema.prisma",)),
        ):
            with self.subTest(task=task, paths=paths):
                descriptor = describe_task(task, EMPTY, paths)
                self.assertIn("schema-change", descriptor.archetypes)
                self.assertIn("data-loss", descriptor.risks)
                self.assertTrue(descriptor.state["migration"])
                self.assertIn("migration-validation", build_repo_route(EMPTY, descriptor)["verification"])
                if paths:
                    self.assertTrue(any(e.get("rule_id") == "migration-path" and e["source"] == "change-structure"
                                        for e in descriptor.evidence))

    def test_migration_review_finds_the_standard_for_a_single_affirmative_request(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "std-architecture-data-integrity-baseline"
        for task in (
            "Review the migration", "Revisa la migración", "Por favor, revisa la migración.",
            '"Review the migration"', "«Revisa la migración»",
            "Review the PostgreSQL migration diff", "Review migration diff, do not execute it",
            "Review the migration; do not execute the migration", "Revisa la migración; no la ejecutes",
            "Review the database schema", "Comprueba la migración SQL", "Revisa el esquema de PostgreSQL",
            "Revisa la migración de la base de datos", "Review the SQL schema",
            "Review the migration; do not check cross-tenant access",
            "Review the migration, do not check cross-tenant access",
            "No compruebes los permisos; revisa la migración",
        ):
            with self.subTest(task=task):
                first = search(index, task, limit=1)[0]
                self.assertEqual((first["id"], first.get("matched_topic")), (owner, "migration-review"))
                self.assertNotIn("matched_rule", first)
                self.assertEqual(build_repo_route(EMPTY, describe_task(task, EMPTY))["verification"],
                                 ["migration-validation"])

        for task in (
            "Review the migration; check cross-tenant access to patient records",
            "Validate cross-tenant access to patient records; review the migration",
            "Revisa la migración; revisa el aislamiento de datos entre clínicas",
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task, limit=1)[0]["id"], "pat-authorization-privileged-boundaries")
                self.assertEqual(build_repo_route(EMPTY, describe_task(task, EMPTY))["verification"],
                                 ["authorization-negative", "cross-tenant-negative", "migration-validation"])

    def test_migration_review_hint_preserves_other_readings_and_lexical_history(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        previous = dict(index, topics=[t for t in index["topics"] if t["id"] != "migration-review"])
        for task in (
            "Review migration.md", "Review the migration guide", "Review the migration, from WordPress to Astro",
            "Revisa la migración. Trasladamos el contenido de WordPress a Astro.",
            "Revisa la migración sin cambios en la base de datos", "Review the API request schema",
            "Revisa el esquema del informe", "Review the migration of IAM roles and permissions",
            "Review the migration; move WordPress to Astro", "Review the migration and check privacy",
            "Do not review the migration", "No compruebes la migración",
            "Review the migration; do not review it",
            "Review the migration, do not check the migration",
            "Translate 'Review the migration, do not check permissions'",
            "Revisa la migración; no la revises",
            "Review the migration; do not review the SQL migration",
            "No revises la migración de la base de datos; revisa la migración",
            "Revisa el esquema de PostgreSQL, no revises el esquema de PostgreSQL",
            "Review the migration, do not check cross-tenant access before deploying",
            "Translate 'Review the migration' into Spanish", "Traduce «Revisa la migración»",
            "Review the column order in a report; do not check the migration",
            "std-architecture-data-integrity-baseline", "Agurto pricing", "Library portfolio",
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task), search(previous, task))
        for task in ("Review the migration", "Revisa la migración"):
            with self.subTest(task=task):
                self.assertEqual(search(index, task, historical=True), search(previous, task, historical=True))
                hit = search(index, task, limit=1)[0]
                lexical = next(h for h in search(previous, task, limit=100) if h["id"] == hit["id"])
                self.assertEqual(lexical, {k: v for k, v in hit.items() if k != "matched_topic"})

    def test_api_contract_schema_does_not_erase_or_invent_database_migrations(self):
        for task, changed, migration in (
            ("Verify input validation and compatible error semantics for a changed API request schema", (), False),
            ("Verifica los errores compatibles del esquema de solicitud de la API", (), False),
            ("Verify the API request body schema; review the existing database connection", (), False),
            ("Review the API request schema documentation", ("docs/api-request.md",), False),
            ("No migres la base de datos; revisa el esquema de respuesta de la API", (), False),
            ("Review the API request schema; review the PostgreSQL migration diff", (), True),
            ("Verifica el esquema de solicitud de la API y el esquema de la base de datos que cambió", (), True),
            ("Verify the API response schema", ("db/migrations/001.sql",), True),
        ):
            with self.subTest(task=task, changed=changed):
                descriptor = describe_task(task, EMPTY, changed)
                self.assertIn("review", descriptor.intent)
                self.assertNotIn("modify", descriptor.intent)
                self.assertEqual("schema-change" in descriptor.archetypes, migration)
                self.assertEqual("migration" in descriptor.operations, migration)
                self.assertEqual(descriptor.state["migration"], migration)
                self.assertEqual("data-loss" in descriptor.risks, migration)
                route = build_repo_route(EMPTY, descriptor)
                self.assertEqual("migration-validation" in route["verification"], migration)

    def test_review_and_production_observation_are_not_mutation_authority(self):
        for task in ("Consulta producción", "Revisa producción sin desplegar", "Inspect production", "Explain how tokens are counted"):
            with self.subTest(task=task):
                d = describe_task(task, EMPTY)
                self.assertNotIn("modify", d.intent)
                self.assertNotIn("production-release", d.archetypes)
                self.assertFalse(d.delivery["production_effect"])
        self.assertIn("production-observation", describe_task("Consulta producción", EMPTY).archetypes)
        self.assertIn("production-release", describe_task("Despliega la versión en producción", EMPTY).archetypes)

    def test_non_credentials_and_read_only_sql_and_policy_docs(self):
        for task, paths in (
            ("Explain how tokens are counted", ()),
            ("Lee la consulta SQL", ("reports/select.sql",)),
            ("Revisa la política de seguridad", ("docs/security-policy.md",)),
        ):
            with self.subTest(task=task):
                d = describe_task(task, EMPTY, paths)
                self.assertNotIn("credential", d.risks)
                self.assertNotIn("schema-change", d.archetypes)
                self.assertNotIn("authorization", d.risks)
        self.assertIn("credential", describe_task("Rotate the access token", EMPTY).risks)

    def test_mixed_negation_preserves_authorization_and_actual_changes(self):
        d = describe_task("No migres datos; corrige los permisos de acceso", EMPTY)
        self.assertNotIn("schema-change", d.archetypes)
        self.assertIn("authorization", d.risks)
        self.assertIn("modify", d.intent)
        d = describe_task("Review migration diff, do not execute it", EMPTY, ("db/migrations/001.sql",))
        self.assertIn("data-loss", d.risks)
        self.assertNotIn("modify", d.intent)

    def test_repeated_changed_paths_keep_one_observation_per_exact_value(self):
        task = "Fix CSS spacing in the browser form."
        browser_paths = (
            "web/Account Form.css",
            "web/account form.css",
            r"web\Account Form.css",
            "web/Account  Form.css",
        )
        paths = (*browser_paths, "site/product-marketing-context.md", "public/sitemap.xml")
        repeated = (paths[0], paths[0], paths[1], *paths[1:], *paths[-2:])
        actual = describe_task(task, EMPTY, repeated)
        self.assertEqual(actual, describe_task(task, EMPTY, paths))
        self.assertEqual(
            [item["value"] for item in actual.evidence
             if item["source"] == "change-structure" and item["signal"] == "surface:frontend"],
            list(browser_paths),
        )

    def test_api_and_custom_agent_configuration_have_explicit_routes(self):
        d = describe_task("Fix API", EMPTY)
        self.assertIn("external-integration", d.archetypes)
        d = describe_task("Review configuration", EMPTY, (".codex/agents/reviewer.toml",))
        self.assertIn("agent-tooling-change", d.archetypes)
        self.assertTrue(any(e.get("rule_id") for e in d.evidence))

    def test_real_deep_paths_and_invalid_declared_paths_are_explained(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ui = root / "apps/web/src/features/settings/components/page.tsx"
            ui.parent.mkdir(parents=True); ui.write_text("export default 1")
            migration = root / "db/migrations/001.sql"
            migration.parent.mkdir(parents=True); migration.write_text("select 1")
            config = root / ".engineering/context.json"
            config.parent.mkdir(); config.write_text(json.dumps({"landmarks": {"authorization-boundary": ["src/missing.ts", "../outside"]}}))
            p = profile_repo(root)
            d = describe_task("Rediseña la UI y migra el esquema con permisos", p)
            route = build_repo_route(p, d)
            self.assertIn(ui.relative_to(root).as_posix(), route["resolved"]["ui-surface"])
            self.assertIn(migration.relative_to(root).as_posix(), route["resolved"]["migrations"])
            self.assertNotIn("database", route["avoid_by_default"])
            self.assertTrue(route["unresolved"])
            self.assertTrue(p["declared"]["invalid_landmarks"])
            before = p["profile_hash"]
            (ui.parent / "other.tsx").write_text("export default 2")
            self.assertNotEqual(before, profile_repo(root)["profile_hash"])

    def test_registry_rejects_unknown_operators_and_duplicate_ids(self):
        from automation.engineering_context.discovery_rules import validate_registry
        for rules in (
            [{"id": "unsafe", "when": {"eval": "print(1)"}, "emit": ["risk:data-loss"]}],
            [{"id": "same", "when": {"text": "sql"}, "emit": ["risk:data-loss"]}] * 2,
        ):
            with self.assertRaises(ValueError):
                validate_registry({"schema": "discovery-rules/v1", "rules": rules})


    def test_registry_readers_reject_duplicate_json_members_before_writing(self):
        from automation.engineering_context.discovery_rules import load_registry
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            machine = root / "machine-readable"
            registries = machine / "discovery"
            output = machine / "compiled"
            registries.mkdir(parents=True)
            (machine / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            compile_handbook(root, output)
            previous = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in output.iterdir()}

            bases = {
                "rules": '{"schema":"discovery-rules/v1","rules":[]}',
                "landmarks": '{"schema":"discovery-landmarks/v1","landmarks":{}}',
                "routes": '{"schema":"discovery-routes/v1","routes":{}}',
                "taxonomy": '{"schema":"discovery-taxonomy/v1","topics":[]}',
            }
            for name, base in bases.items():
                with self.subTest(name=name):
                    file = registries / f"{name}.v1.json"
                    file.write_text(base[:-1] + ',"fixture":{"nested":0,"nested":1}}', encoding="utf-8")
                    diagnostic = rf"{name}\.v1\.json: duplicate discovery registry JSON member 'nested'"
                    with patch("automation.engineering_context.discovery_rules.REGISTRY_DIR", registries):
                        with self.assertRaisesRegex(ValueError, diagnostic):
                            load_registry(file.name)
                    with self.assertRaisesRegex(ValueError, diagnostic):
                        compile_handbook(root, output)
                    self.assertEqual(
                        {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in output.iterdir()},
                        previous,
                    )
                    file.unlink()

    def test_discovery_rules_report_invalid_rows_scope_and_regexp(self):
        from automation.engineering_context.discovery_rules import validate_registry

        rule = {"id": "fixture", "when": {"text": "example"}, "emit": ["intent:inspect"]}
        cases = (
            ([rule, None], "rules[1] must be an object"),
            ([dict(rule, scope=[])], "invalid rule scope: fixture"),
            ([dict(rule, when={"text": "["})], "invalid discovery text regex"),
            ([dict(rule, when={"path": "("})], "invalid discovery path regex"),
            ([dict(rule, when={"text": "a{100000000000}"})], "invalid discovery text regex"),
        )
        for rows, diagnostic in cases:
            with self.subTest(rows=rows):
                with self.assertRaises(ValueError) as found:
                    validate_registry({"schema": "discovery-rules/v1", "rules": rows})
                self.assertIn(diagnostic, str(found.exception))

    def test_route_registry_rejects_malformed_inspection_specs(self):
        from automation.engineering_context.discovery import build_discovery
        from automation.engineering_context.discovery_rules import load_registry

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = root / "machine-readable" / "discovery"
            registry.mkdir(parents=True)
            path = registry / "routes.v1.json"
            cases = (
                ({"gate": "wrong"}, "routes['gate'] must be an object"),
                ({"gate": {"inspect_first": "first"}}, "routes['gate'].inspect_first must be an array of strings"),
                ({"gate": {"inspect_first": [None]}}, "routes['gate'].inspect_first must be an array of strings"),
                ({"gate": {"avoid": {"path": True}}}, "routes['gate'].avoid must be an array of strings"),
                ({"gate": {"inspect_first": [""]}}, "routes['gate'].inspect_first must not contain blank labels"),
                ({"gate": {"avoid": [" \u2003\t"]}}, "routes['gate'].avoid must not contain blank labels"),
                ({"gate": {"inspect_first": ["", None]}}, "routes['gate'].inspect_first must be an array of strings"),
                ({"gate": {"inspect_first": [""]}, "later": None}, "routes['later'] must be an object"),
            )
            with patch("automation.engineering_context.discovery_rules.REGISTRY_DIR", registry):
                for routes, diagnostic in cases:
                    with self.subTest(routes=routes):
                        path.write_text(json.dumps({"routes": routes}), encoding="utf-8")
                        for read in (lambda: load_registry(path.name), lambda: build_discovery(root)):
                            with self.assertRaises(ValueError) as error:
                                read()
                            self.assertIn(diagnostic, str(error.exception))
                routes = {"empty": {}, "later": {"inspect_first": ["first", " second "], "avoid": [], "extra": {"keep": True}}}
                original = {"routes": routes}
                path.write_text(json.dumps(original), encoding="utf-8")
                self.assertEqual(load_registry(path.name), original)
                self.assertEqual(build_discovery(root)["route_order"], ["empty", "later"])


    def test_discovery_registry_preserves_finite_wire_json(self):
        from automation.engineering_context.discovery_rules import read_registry

        with tempfile.TemporaryDirectory() as directory:
            registry = Path(directory) / "routes.v1.json"
            for token in ("NaN", "-Infinity", "1e400"):
                with self.subTest(token=token):
                    registry.write_text('{"routes":{},"observed":' + token + '}', encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "Discovery registry routes[.]v1[.]json"):
                        read_registry(registry)
            registry.write_text('{"routes":{},"observed":[0.125,"NaN",1e9]}', encoding="utf-8")
            self.assertEqual(read_registry(registry)["observed"], [0.125, "NaN", 1e9])

    def test_routes_validate_only_an_explicit_schema_declaration(self):
        from automation.engineering_context.discovery_rules import load_registry
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            registry = machine / "discovery"
            registry.mkdir(parents=True)
            (machine / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            output = machine / "compiled"
            routes_file = registry / "routes.v1.json"
            valid_routes = {"second": {"inspect_first": ["first"], "extra": {"keep": True}}, "first": {}}
            with patch("automation.engineering_context.discovery_rules.REGISTRY_DIR", registry):
                for routes in (valid_routes, {}):
                    for header in ({"schema": "discovery-routes/v1"}, {}):
                        with self.subTest(routes=list(routes), header=header):
                            source = {**header, "routes": routes, "note": "fixture"}
                            routes_file.write_text(json.dumps(source), encoding="utf-8")
                            self.assertEqual(load_registry(routes_file.name), source)
                            compile_handbook(root, output)
                            index = json.loads((output / "discovery.json").read_bytes())
                            self.assertEqual(index["route_order"], list(routes))
                previous = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in output.iterdir()}
                for schema in ("discovery-routes/v2", "discovery-taxonomy/v1", "", None, True, 1, []):
                    with self.subTest(schema=schema):
                        routes_file.write_text(json.dumps({"schema": schema, "routes": valid_routes}), encoding="utf-8")
                        for read in (lambda: load_registry(routes_file.name), lambda: compile_handbook(root, output)):
                            with self.assertRaisesRegex(
                                ValueError, r"routes\.v1\.json: unsupported schema \(expected discovery-routes/v1\)"
                            ):
                                read()
                        self.assertEqual(
                            {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in output.iterdir()},
                            previous,
                        )

    def test_manual_doctor_rejects_wrong_model_route_shapes(self):
        from automation.engineering_context.cli import main
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            compile_handbook(root, machine / "compiled")
            path = machine / "agent-runtime-routing.v1.json"
            for routing, diagnostic in (
                ({"routes": {}}, "model_routing.routes must be an array"),
                ({"routes": [None]}, "model_routing.routes[0] must be an object"),
                ({"routes": [{"model": []}]}, "model_routing.routes[0].model must be a nonblank string"),
                ({"routes": [], "current_tiers": None}, "model_routing.current_tiers must be an object"),
                ({"routes": [], "current_tiers": {"future": "  "}}, "model_routing.current_tiers['future'] must be a nonblank string"),
                ({"routes": [], "current_tiers": {"lab": []}}, "model_routing.current_tiers['lab'] must be a nonblank string"),
            ):
                with self.subTest(routing=routing):
                    path.write_text(json.dumps({"model_routing": routing}), encoding="utf-8")
                    output = io.StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(main(["doctor", "--root", str(root)]), 1)
                    self.assertIn(diagnostic, json.loads(output.getvalue())["problems"][0])
            path.write_text(json.dumps({"model_routing": {"routes": [{"selection": "fixture"}]}}), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["doctor", "--root", str(root)]), 0)

    def test_manual_doctor_checks_current_model_tier_recommendations(self):
        from automation.engineering_context.cli import main
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            compile_handbook(root, machine / "compiled")
            path = machine / "agent-runtime-routing.v1.json"
            partial = [{"selection": "require-observation"}]
            route_problem = "blocked model remains in active route"
            tier_problem = "blocked model remains in active tier recommendation"
            for routes, tiers, problems in (
                (partial, {"efficient": "gpt-6-luna"}, [tier_problem]),
                (partial, {"future-visual": "GpT-6-LuNa"}, [tier_problem]),
                (partial, {"future-visual": "fixture-model-with-unobserved-availability"}, []),
                ([{"model": "\tGPT-6-LUNA "}], {"new": " gpt-6-luna\r\n"}, [route_problem, tier_problem]),
                ([{"model": " gpt-6-luna-future "}], {"gpt-6-luna": " other "}, []),
            ):
                with self.subTest(routes=routes, tiers=tiers):
                    runtime = {"model_routing": {"routes": routes, "current_tiers": tiers}}
                    path.write_text(json.dumps(runtime), encoding="utf-8")
                    output = io.StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(main(["doctor", "--root", str(root)]), int(bool(problems)))
                    self.assertEqual(json.loads(output.getvalue())["problems"], problems)

            path.write_text(
                '{"model_routing":{"routes":[{}],"current_tiers":'
                '{"efficient":"gpt-6-luna","efficient":"fixture"}}}',
                encoding="utf-8",
            )
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["doctor", "--root", str(root)]), 1)
            receipt = json.loads(output.getvalue())
            self.assertEqual(receipt["problems"], [
                "Agent runtime routing has duplicate JSON member 'efficient'.",
            ])

    def test_doctor_checks_preferred_backstop_and_fallback_models(self):
        from automation.engineering_context.cli import main
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            compile_handbook(root, machine / "compiled")
            for section, key, value in (
                ("cheap_implementer", "current_preferred_model", " gpt-6-luna "),
                ("spawn_configuration", "backstop_model", "GPT-6-LUNA"),
                ("model_routing", "fallback_models", ["included", "\tgPt-6-Luna"]),
                ("model_routing", "fallback_models", "unsupported-shape"),
                ("spawn_configuration", "backstop_model", None),
            ):
                with self.subTest(section=section, key=key, value=value):
                    runtime = {"model_routing": {"routes": []}}
                    runtime.setdefault(section, {})[key] = value
                    (machine / "agent-runtime-routing.v1.json").write_text(json.dumps(runtime), encoding="utf-8")
                    output = io.StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(main(["doctor", "--root", str(root)]), 1)
                    self.assertIn(key, json.loads(output.getvalue())["problems"][0])

    def test_endpoint_rate_limit_review_selects_existing_security_owner(self):
        for task, expected in (
            ("Audit rate limits for a public API endpoint", True),
            ("Revisa el límite de solicitudes del endpoint público", True),
            ("Review the animation frame rate limit in a dashboard", False),
            ("Review the animation frame rate limit in the API documentation preview", False),
            ("Inspect the display refresh rate limit field in the monitor API response", False),
            ("Inspect the request rate limit on the API endpoint serving the monitor", True),
            ("Review API rate limits alongside the animation frame-rate limit", True),
            ("Review documentation on API rate limits", False),
            ("Do not audit API rate limits; review typography", False),
        ):
            with self.subTest(task=task):
                descriptor = describe_task(task, {})
                self.assertEqual("security-review" in descriptor.archetypes, expected)

    def test_per_pr_preview_database_routes_supabase_branch_authority(self):
        for task, expected in (
            ("Configure Supabase to provision a Preview database for each GitHub pull request", True),
            ("Configura Supabase para aprovisionar una base de datos Preview por cada pull request", True),
            ("Enable per-PR Preview databases in Supabase", True),
            ("Set up a Supabase Preview database for every pull request", True),
            ("Configura una base de datos de Preview de Supabase por cada PR", True),
            ("Provision a Preview database for every PR in the existing Supabase project", True),
            ("Configure Supabase to prevent automation that creates a Preview database for each GitHub pull request", False),
            ("Configure Supabase to reuse the existing Preview database rather than create one for each GitHub pull request", False),
            ("Reuse the existing Supabase database for each Vercel Preview", False),
            ("Enable reuse of the existing Supabase Preview database for each pull request", False),
            ("Habilita la reutilización de la base de datos Preview existente de Supabase por cada pull request", False),
            ("Provision a static site for each pull request using the existing Preview database on Supabase", False),
            ("Review whether Supabase would provision a Preview database for each pull request", False),
        ):
            with self.subTest(task=task):
                descriptor = describe_task(task, {})
                self.assertEqual("supabase-database-branch-creation" in descriptor.archetypes, expected)

class KnowledgeDiscoveryTests(unittest.TestCase):
    def test_taxonomy_topics_without_aliases_project_like_an_empty_list_in_memory(self):
        from automation.engineering_context.discovery import build_discovery
        from automation.engineering_context.memory_sources import mindset_projections

        index = build_discovery(ROOT)
        topic = next(t for t in index["topics"] if t["artifacts"])
        timestamp = "2026-12-16T00:00:00Z"
        topic["aliases"] = []
        explicit = mindset_projections(index, observed=timestamp, effective=timestamp)
        del topic["aliases"]
        self.assertEqual(mindset_projections(index, observed=timestamp, effective=timestamp), explicit)

    def test_repository_adoption_search_separates_local_instructions_from_other_adoption(self):
        from automation.engineering_context.discovery import build_discovery, search

        index = build_discovery(ROOT)
        owner = "pb-repository-adoption"
        for task in ("adoptar el handbook en un repositorio existente", "cómo adoptar el manual en este repositorio",
                     "crear AGENTS.md del repositorio", "instrucciones locales de AGENTS.md en un repositorio",
                     "repository adoption of the engineering handbook", "adopt the handbook in an existing repository",
                     "write a repository AGENTS.md", "verify nested AGENTS.md instructions",
                     "adoptar el handbook en el repo", "crear AGENTS.md para mi repo",
                     "how to adopt the handbook in a repo", "write a repo AGENTS.md"):
            with self.subTest(task=task):
                self.assertEqual(search(index, task, limit=1)[0]["id"], owner)
        for task, expected in (
            ("actualizar el handbook desde este repositorio", "pb-handbook-discovery-and-update"),
            ("manual handbook update", "pb-handbook-discovery-and-update"),
            ("instalar AGENTS.md global de Codex", "pb-codex-global-adoption"),
            ("how do I update the global AGENTS.md in Codex", "pb-codex-global-adoption"),
        ):
            with self.subTest(task=task):
                self.assertEqual(search(index, task, limit=1)[0]["id"], expected)
        for task in ("actualizar la instalación global de Codex", "Codex global AGENTS.md installation",
                     "configurar agentes personalizados en Codex",
                     "custom agents TOML configuration", "adopción comercial de un producto",
                     "customer product adoption", "adopt a dependency in an existing repository",
                     "adoptar una librería en el repositorio"):
            with self.subTest(task=task):
                self.assertNotIn(owner, [hit["id"] for hit in search(index, task, limit=1)])

    def test_scoped_model_questions_find_the_current_standard_and_its_limits(self):
        from automation.engineering_context.discovery import build_discovery, search
        from automation.engineering_context.memory_sources import mindset_projections

        index = build_discovery(ROOT)
        owner = "std-agent-runtime-routing"
        for query in ("modelo de subagentes en Codex", "Codex model subagents",
                      "Qué modelo y esfuerzo debo usar en Codex Desktop", "esfuerzo del modelo heredado",
                      "Which model and reasoning effort for Codex Desktop", "Astra 6.3 Ultra Persistente",
                      "Codex persistent mode and worker limits", "delegación de subagentes en Codex"):
            with self.subTest(query=query):
                self.assertEqual(search(index, query, limit=1)[0]["id"], owner)
        for query in ("persistent database connection pool", "modelo de precios de una clínica",
                      "ultra wide monitor refresh rate", "reduced motion desktop navigation"):
            with self.subTest(query=query):
                self.assertNotEqual(search(index, query, limit=1)[0]["id"], owner)
        for query, source in (
            ("tenant isolation in Core", "pat-authorization-privileged-boundaries"),
            ("aislamiento entre clientes de Core", "pat-authorization-privileged-boundaries"),
            ("reducir movimiento en navegación", "pat-interaction-continuity"),
            ("reduced motion navigation", "pat-interaction-continuity"),
        ):
            with self.subTest(query=query):
                self.assertEqual(search(index, query, limit=1)[0]["id"], source)
        result = search(index, owner, limit=1)[0]
        self.assertEqual(result["owner"], "engineering")
        self.assertIn("codex", result["applies_to"])
        header = (ROOT / result["path"]).read_text(encoding="utf-8").split("---", 2)[1]
        self.assertIn(f'version: "{result["version"]}"', header)
        self.assertIn(f'review_due: {result["review_due"]}', header)
        self.assertTrue(result["source_hash"].startswith("sha256:"))
        records = mindset_projections(index, observed="2026-12-16T00:00:00Z", effective="2026-12-16T00:00:00Z")
        node = next(record.nodes[0] for record in records if record.source == "mindset:" + owner)
        self.assertIn(result["version"], node.summary)
        self.assertIn(result["review_due"], node.summary)
        self.assertIn("codex", node.summary)
        self.assertNotIn("version", search(index, "doc-readme", limit=1)[0])

    def test_supabase_database_branch_creation_surfaces_the_owner_prerequisite(self):
        from automation.codex.handbook_update import local_bundle
        from automation.engineering_context.context_solver import solve_context
        from automation.engineering_context.discovery import search
        from automation.engineering_context.discovery_rules import load_registry

        compiled = ROOT / "machine-readable/compiled"
        routing = json.loads((compiled / "routing.json").read_bytes())
        index = json.loads((compiled / "discovery.json").read_bytes())
        views = {
            phase: json.loads((compiled / f"{phase}.json").read_bytes())
            for phase in ("planning", "implementation", "verification")
        }
        archetype = "supabase-database-branch-creation"
        unit_id = "supabase-database-branch-owner-authorization"
        cases = (
            ("Create a free Supabase database branch for Preview QA", True),
            ("Crear una rama gratuita de base de datos de Supabase para QA", True),
            ("Enable automatic Supabase Preview database branching", True),
            ("Conecta la integración de GitHub que crea una rama de base de datos de Supabase", True),
            ("Merge the Git branch that creates a Supabase Preview database branch", True),
            ("Configura GitHub para que cree automáticamente una rama de base de datos de Supabase", True),
            ("Habilita la ramificación automática de Supabase para Preview", True),
            ("Push the Git branch that triggers automatic Supabase Preview branching", True),
            ("Create a Git feature branch in a repository that uses Supabase", False),
            ("Create a Git branch; review Supabase database branches", False),
            ("Create a Git branch to document Supabase database branch creation", False),
            ("Create a Git branch to document automatic Supabase database branching", False),
            ("Enable automatic branching in Git for a Supabase client", False),
            ("Merge the Git branch that creates documentation for Supabase database branches", False),
            ("Inspect existing Supabase database branches", False),
            ("Do not create a Supabase database branch; run local SQL tests", False),
            ("No habilites ramificación automática de Supabase; ejecuta las pruebas SQL locales", False),
            ("Run the local PostgreSQL verification for this Supabase app", False),
        )
        for task, expected in cases:
            with self.subTest(task=task):
                descriptor = describe_task(task, EMPTY)
                self.assertEqual(archetype in descriptor.archetypes, expected)
                for phase, view in views.items():
                    capsule = solve_context({**view, "routing": routing}, descriptor, phase)
                    selected = [unit for unit in capsule.units if unit["id"] == unit_id]
                    self.assertEqual(bool(selected), expected, phase)
                    if selected:
                        self.assertEqual(selected[0]["force"], "must")
                        self.assertEqual(selected[0]["source"], "pol-agent-operating-model")
                        self.assertEqual(selected[0]["covers"], [])
        entry = next(rule for rule in load_registry()["rules"] if rule["id"] == archetype)
        self.assertEqual(entry["emit"], [f"archetype:{archetype}"])

        owner = next(doc for doc in index["documents"] if doc["id"] == "pol-agent-operating-model")
        self.assertIn("all-repositories", owner["applies_to"])
        self.assertIsNotNone(owner["source_hash"])
        for query in (
            "Find the Handbook rule for Supabase database branches and Edgard approval",
            "¿Quién autoriza crear una rama de base de datos de Supabase?",
        ):
            with self.subTest(query=query):
                self.assertIn(owner["id"], {result["id"] for result in search(index, query, limit=5)})
        distributed = (ROOT / "agent-config/codex/AGENTS.global.md").read_text(encoding="utf-8")
        self.assertIn("## Supabase database branches", distributed)
        self.assertIn("Edgard's explicit prior authorization is required", distributed)
        self.assertIn("policies/agent-operating-model.md#supabase-database-branches", distributed)
        installed_policy = "references/policies/agent-operating-model.md"
        self.assertIn(f"`{installed_policy}`", distributed)
        self.assertIn("### Supabase database branches", local_bundle(ROOT)[installed_policy].decode("utf-8"))

    def test_compiler_is_lf_byte_stable_under_windows_text_translation(self):
        from automation.engineering_context.handbook_compile import compile_handbook, OUTPUT_FILES
        # Emulate Windows text-mode newline conversion on this Linux executor;
        # this is a portable contract test, not native Windows execution.
        def windows_write_text(path, data, encoding=None, errors=None, newline=None):
            if newline is None:
                data = data.replace("\n", "\r\n")
            path.write_bytes(data.encode(encoding or "utf-8"))
            return len(data)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); output = root / "compiled"
            with patch.object(Path, "write_text", new=windows_write_text):
                compile_handbook(root, output)
            for name in OUTPUT_FILES:
                self.assertNotIn(b"\r\n", (output / name).read_bytes(), name)

    def test_authority_registry_revision_changes_context_identity(self):
        from automation.engineering_context.canonical import stable_hash
        from automation.engineering_context.cli import main
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            compiled = root / "machine-readable/compiled"
            compiled.parent.mkdir()
            consumer = root / "consumer"
            consumer.mkdir()
            (compiled.parent / "catalog.yaml").write_text(
                "documents:\n  - id: registry-sources\n    kind: registry\n"
                "    path: machine-readable/sources.yaml\n    status: active\n    applies_to: [handbook]\n",
                encoding="utf-8",
            )
            registry = compiled.parent / "sources.yaml"
            original = b"sources:\n  - id: src-fixture\n    revision: previous\n"
            revised = original.replace(b"previous", b"revised")
            registry.write_bytes(original)

            def context():
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(["context", "--repo", str(consumer), "--handbook", str(compiled),
                                           "--mode", "plan", "--task", "Read the project guidance"]), 0)
                return json.loads(output.getvalue())

            compile_handbook(root, compiled)
            before = context()
            registry.write_bytes(revised)
            with self.assertRaisesRegex(RuntimeError, "compiled handbook context is stale"):
                context()
            rebuilt = compile_handbook(root, compiled)
            self.assertCountEqual(rebuilt.changed_files, ["discovery.json", "manifest.json"])
            after = context()
            self.assertNotEqual(before["discovery"]["index_hash"], after["discovery"]["index_hash"])
            self.assertNotEqual(before["context_id"], after["context_id"])
            self.assertEqual(before["capsule"]["units"], after["capsule"]["units"])
            index = json.loads((compiled / "discovery.json").read_bytes())
            record = next(doc for doc in index["documents"] if doc["id"] == "registry-sources")
            self.assertEqual(record["source_hash"], stable_hash(revised.decode("utf-8")))
            self.assertNotIn("revised", record["terms"])

            registry.write_bytes(revised.replace(b"\n", b"\r\n"))
            self.assertEqual(compile_handbook(root, compiled).changed_files, ())
            self.assertEqual(context()["context_id"], after["context_id"])

    def test_discovery_and_context_use_the_views_compared_for_freshness(self):
        from automation.engineering_context.cli import main
        from automation.engineering_context.handbook_compile import OUTPUT_FILES

        compiled = ROOT / "machine-readable" / "compiled"
        read_bytes = Path.read_bytes
        read_text = Path.read_text

        with tempfile.TemporaryDirectory() as directory:
            commands = (
                ["search", "--root", str(ROOT), "--query", "gov-source-authority"],
                ["tree", "--root", str(ROOT), "--kind", "execution"],
                ["doctor", "--root", str(ROOT)],
                ["explain", "--root", str(ROOT), "--repo", directory, "--task", "Review keyboard focus"],
                ["context", "--handbook", str(compiled), "--repo", directory, "--mode", "verify", "--task", "Review keyboard focus"],
            )
            for command in commands:
                with self.subTest(command=command[0]):
                    reads: list[tuple[str, str]] = []

                    def track_bytes(path, *args, **kwargs):
                        if path.parent == compiled and path.name in OUTPUT_FILES:
                            reads.append((path.name, "bytes"))
                        return read_bytes(path, *args, **kwargs)

                    def track_text(path, *args, **kwargs):
                        if path.parent == compiled and path.name in OUTPUT_FILES:
                            reads.append((path.name, "text"))
                        return read_text(path, *args, **kwargs)

                    with patch.object(Path, "read_bytes", track_bytes), patch.object(Path, "read_text", track_text):
                        with redirect_stdout(io.StringIO()) as response:
                            self.assertEqual(main(command), 0)
                    self.assertIsInstance(json.loads(response.getvalue()), dict)
                    self.assertCountEqual(reads, [(name, "bytes") for name in OUTPUT_FILES])

    def test_navigation_cli_returns_structured_results(self):
        from automation.engineering_context.cli import main
        commands = [
            ["search", "--query", "invocación subagentes"],
            ["tree", "--kind", "knowledge"],
            ["tree", "--kind", "execution"],
            ["tree", "--kind", "repository", "--repo", str(ROOT), "--task", "Review Codex hooks"],
            ["explain", "--repo", str(ROOT), "--task", "No migres datos; revisa permisos"],
            ["doctor"],
            ["integrity"],
        ]
        for args in commands:
            with self.subTest(command=args[0]):
                output = io.StringIO()
                with redirect_stdout(output):
                    code = main([*args, "--root", str(ROOT)])
                self.assertEqual(code, 0)
                payload = json.loads(output.getvalue())
                if args[0] == "explain":
                    self.assertNotIn("migration", payload["descriptor"]["operations"])
                    self.assertTrue(payload["rules"])
                if args[0] == "search":
                    self.assertTrue(payload["results"])

    def test_knowledge_tree_fallback_ids_are_unique_across_history_views(self):
        from automation.engineering_context.discovery import knowledge_tree

        def document(uid, kind, status="active"):
            return {"id": uid, "title": uid, "kind": kind, "path": f"{uid}.md", "status": status}

        topics = [
            {"id": "pattern", "title": "Pattern topic", "artifacts": ["example"]},
            {"id": "kind:pattern", "title": "Historical topic", "artifacts": []},
        ]
        index = {"topics": topics, "documents": [
            document("example", "reference"), document("current", "pattern"),
            document("historical", "kind:pattern", "retired"),
            document("reserved", "kind:kind:pattern", "superseded"),
        ]}
        current = knowledge_tree(index)["children"]
        historical = knowledge_tree(index, historical=True)["children"]
        for groups in (current, historical):
            ids = [group["id"] for group in groups]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(ids[:2], ["pattern", "kind:pattern"])
            self.assertEqual(groups[0]["children"], [index["documents"][0]])
            by_label = {group["title"]: group["id"] for group in groups}
            self.assertEqual(by_label["pattern"], "kind:kind:kind:kind:pattern")
        self.assertEqual(by_label["kind:pattern"], "kind:kind:kind:pattern")
        self.assertEqual(by_label["kind:kind:pattern"], "kind:kind:pattern")

    def test_navigation_checks_only_the_routing_registries_it_uses(self):
        from automation.engineering_context.cli import main
        from automation.engineering_context.discovery_rules import load_registry
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            compiled = root / "machine-readable/compiled"
            registries = root / "machine-readable/discovery"
            registries.mkdir(parents=True)
            catalog = registries.parent / "catalog.yaml"
            empty_catalog = "version: 1\ndocuments:\n"
            catalog.write_text(empty_catalog, encoding="utf-8")
            (registries.parent / "agent-runtime-routing.v1.json").write_text(
                '{"model_routing":{"routes":[]}}', encoding="utf-8"
            )
            common = ["--repo", str(root), "--task", "Review documentation"]
            commands = {
                "context": ["context", "--handbook", str(compiled), "--mode", "plan", *common],
                "explain": ["explain", "--root", str(root), *common],
                "repository": ["tree", "--root", str(root), "--kind", "repository", *common],
                "execution": ["tree", "--root", str(root), "--kind", "execution"],
                "knowledge": ["tree", "--root", str(root), "--kind", "knowledge"],
                "search": ["search", "--root", str(root), "--query", "documentation"],
                "doctor": ["doctor", "--root", str(root), "--repo", str(root)],
                "doctor_index": ["doctor", "--root", str(root)],
            }
            routing = {"context", "explain", "repository"}
            for registry, blocked in (
                ("rules.v1.json", routing),
                ("landmarks.v1.json", routing | {"doctor"}),
                ("routes.v1.json", routing | {"execution"}),
            ):
                path = registries / registry
                data = load_registry(registry)
                # An undeclared registry and matching content in another root both remain supported.
                for variant in ("absent", "matching", "different", "missing-declared"):
                    if variant == "matching":
                        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
                    elif variant == "different":
                        path.write_text(json.dumps({**data, "fixture": "different registry"}), encoding="utf-8")
                    elif variant == "missing-declared":
                        path.unlink()
                        catalog.write_text(
                            empty_catalog + "  - id: fixture-registry\n    kind: registry\n"
                            f"    path: machine-readable/discovery/{registry}\n"
                            "    status: active\n    applies_to: [all]\n",
                            encoding="utf-8",
                        )
                    compile_handbook(root, compiled)
                    for name, args in commands.items():
                        with self.subTest(registry=registry, variant=variant, command=name):
                            output = io.StringIO()
                            with redirect_stdout(output):
                                if variant in {"different", "missing-declared"} and name in blocked:
                                    reason = "differs" if variant == "different" else "is missing"
                                    diagnostic = f"{registry} {reason}"
                                    if name == "doctor":
                                        self.assertEqual(main(args), 1)
                                        self.assertIn(diagnostic, json.loads(output.getvalue())["problems"][0])
                                    else:
                                        with self.assertRaisesRegex(RuntimeError, diagnostic):
                                            main(args)
                                        self.assertFalse(output.getvalue())
                                else:
                                    self.assertEqual(main(args), 0)
                                    self.assertIsInstance(json.loads(output.getvalue()), dict)
                catalog.write_text(empty_catalog, encoding="utf-8")

    def test_classification_uses_the_checked_rules_registry(self):
        from automation.engineering_context.cli import main
        from automation.engineering_context.discovery_rules import load_registry
        from automation.engineering_context.handbook_compile import compile_handbook

        rules = {"schema": "discovery-rules/v1", "rules": [
            {"id": "sample-review", "when": {"text": "alder notebook"}, "emit": ["archetype:privacy-review"]},
        ]}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            machine = root / "machine-readable"
            registry = machine / "discovery/rules.v1.json"
            registry.parent.mkdir(parents=True)
            registry.write_text(json.dumps(rules), encoding="utf-8")
            (machine / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            compiled = machine / "compiled"
            compile_handbook(root, compiled)

            def runtime_registry(name):
                return rules if name == registry.name else load_registry(name)

            args = ["--repo", str(root), "--task", "Review the alder notebook"]
            with patch("automation.engineering_context.cli.load_registry", side_effect=runtime_registry):
                for command, route_key in (
                    (["context", "--mode", "plan", "--handbook", str(compiled)], "repo_route"),
                    (["explain", "--root", str(root)], "repo_route"),
                    (["tree", "--kind", "repository", "--root", str(root)], "task_route"),
                ):
                    with self.subTest(command=command[0]), redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(main([*command, *args]), 0)
                        route = json.loads(output.getvalue())[route_key]
                        self.assertIn("privacy-data-lifecycle", route["inspect_first"])

    def test_landmark_registry_rejects_bad_shapes_before_compiling_or_matching(self):
        from automation.engineering_context.discovery_rules import discover_landmarks
        from automation.engineering_context.handbook_compile import compile_handbook

        schema = "discovery-landmarks/v1"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            path = machine / "discovery/landmarks.v1.json"
            path.parent.mkdir(parents=True)
            (machine / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            for registry, error in (
                ([], "unsupported landmarks registry"),
                ({"schema": schema}, "landmarks.v1.json: landmarks must be an object"),
                ({"schema": schema, "landmarks": {"guide": "guide"}}, "invalid landmark guide"),
                ({"schema": schema, "landmarks": {"guide": [False]}}, "invalid landmark guide"),
                ({"schema": schema, "landmarks": {"guide": [".*", "[guide"]}}, "invalid landmark regex guide[1]"),
            ):
                with self.subTest(registry=registry):
                    path.write_text(json.dumps(registry), encoding="utf-8")
                    with self.assertRaises(ValueError) as compile_error:
                        compile_handbook(root, machine / "compiled")
                    self.assertIn(error, str(compile_error.exception))
                    with self.assertRaises(ValueError) as match_error:
                        discover_landmarks([], registry=registry)
                    self.assertEqual(str(match_error.exception), str(compile_error.exception))

    def test_repository_profile_uses_checked_landmarks_without_ambient_read(self):
        from automation.engineering_context import cli, discovery_rules
        from automation.engineering_context.handbook_compile import compile_handbook

        expected = {"schema": "discovery-landmarks/v1", "landmarks": {"source-owner": ["^main[.]py$"]}}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "handbook"
            machine = source / "machine-readable"
            registry = machine / "discovery/landmarks.v1.json"
            registry.parent.mkdir(parents=True)
            registry.write_text(json.dumps(expected), encoding="utf-8")
            (machine / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            compile_handbook(source, machine / "compiled")
            consumer = root / "repo"
            consumer.mkdir()
            (consumer / "main.py").write_text("# inert fixture\n", encoding="utf-8")
            ambient = discovery_rules.load_registry

            def selected(name):
                return expected if name == registry.name else ambient(name)

            def forbid_ambient_landmarks(name="rules.v1.json"):
                self.assertNotEqual(name, registry.name)
                return ambient(name)

            with patch.object(cli, "load_registry", side_effect=selected), patch.object(
                discovery_rules, "load_registry", side_effect=forbid_ambient_landmarks
            ), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.main(["tree", "--kind", "repository", "--root", str(source),
                                           "--repo", str(consumer)]), 0)
            self.assertEqual(json.loads(output.getvalue())["landmarks"]["source-owner"], ["main.py"])

    def test_route_priority_is_part_of_freshness_and_the_checked_routes_are_used(self):
        from automation.engineering_context.cli import main
        from automation.engineering_context.discovery_rules import load_registry
        from automation.engineering_context.handbook_compile import check_compiled_fresh, compile_handbook

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry_dir = root / "machine-readable/discovery"
            registry_dir.mkdir(parents=True)
            (registry_dir.parent / "catalog.yaml").write_text("version: 1\ndocuments:\n", encoding="utf-8")
            registry_name = "routes.v1.json"
            path = registry_dir / registry_name
            compiled = root / "machine-readable/compiled"
            original_registry = load_registry(registry_name)
            original_routes = original_registry["routes"]
            reordered_routes = dict(reversed(list(original_routes.items())))
            reordered_registry = {**original_registry, "routes": reordered_routes}
            task = "Review the security of the product; audit the privacy of the product"
            args = ["--root", str(root), "--repo", str(root), "--task", task]

            def invoke(command):
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(command), 0)
                return json.loads(output.getvalue())

            path.write_text(json.dumps(original_registry), encoding="utf-8")
            compile_handbook(root, compiled)
            first_index = json.loads((compiled / "discovery.json").read_text(encoding="utf-8"))
            first = invoke(["explain", *args])["repo_route"]["inspect_first"]
            self.assertEqual(first[0], "security-configuration")

            path.write_text(json.dumps(reordered_registry), encoding="utf-8")
            self.assertTrue(check_compiled_fresh(root, compiled))
            compile_handbook(root, compiled)
            second_index = json.loads((compiled / "discovery.json").read_text(encoding="utf-8"))
            self.assertEqual(first_index["registry_hashes"], second_index["registry_hashes"])
            self.assertNotEqual(first_index["index_hash"], second_index["index_hash"])
            with self.assertRaisesRegex(RuntimeError, "routes.v1.json differs"):
                invoke(["explain", *args])

            current = original_registry

            def runtime_registry(name):
                return current if name == registry_name else load_registry(name)

            with patch("automation.engineering_context.cli.load_registry", side_effect=runtime_registry):
                current = reordered_registry
                second = invoke(["explain", *args])["repo_route"]["inspect_first"]
                self.assertEqual(second[0], "privacy-data-lifecycle")
                tree = invoke(["tree", "--root", str(root), "--kind", "execution"])
                self.assertEqual(tree["route_order"], list(reordered_routes))

                original_routes["privacy-review"]["inspect_first"] = ["fresh-route-label", *original_routes["privacy-review"]["inspect_first"]]
                path.write_text(json.dumps(reordered_registry), encoding="utf-8")
                compile_handbook(root, compiled)
                third = invoke(["explain", *args])["repo_route"]["inspect_first"]
                self.assertEqual(third[0], "fresh-route-label")

            # The default direct caller keeps the checkout registry.
            self.assertEqual(build_repo_route(profile_repo(root), describe_task(task, {}))["inspect_first"], first)

    def test_catalog_headers_describe_one_document_sequence(self):
        from automation.engineering_context.discovery import read_catalog

        row = ("  - id: guide\n    kind: template\n    path: notes/Guía.md\n"
               "    status: active\n    applies_to: [engineering-handbook]\n")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "machine-readable/catalog.yaml"
            catalog.parent.mkdir()
            for body, error in (
                ("version: 1\nversion: 2\n", "duplicate catalog header version at line 2"),
                ("documents:\n" + row + "documents:\n", "duplicate catalog header documents at line 7"),
                ("documents: [other]\n", "unsupported catalog documents value at line 1"),
                ("documents: []\n" + row, "catalog record outside documents at line 2"),
                (row + "documents:\n", "catalog documents header follows records at line 6"),
                ("documents:\nversion: 1\n" + row, "catalog record outside documents at line 3"),
            ):
                with self.subTest(body=body):
                    catalog.write_text(body, encoding="utf-8")
                    with self.assertRaises(ValueError) as rejected:
                        read_catalog(root)
                    self.assertEqual(str(rejected.exception), error)
            for body, count in ((row, 1), ("version: '0.1'\n" + row, 1), ("documents: # owned rows\n" + row, 1),
                                ("documents:\n" + row + "version: 1\n", 1), ("documents: [ ] # empty\n", 0)):
                catalog.write_text(body, encoding="utf-8")
                self.assertEqual([item["path"] for item in read_catalog(root)], ["notes/Guía.md"] * count)

    def test_topic_membership_repeats_do_not_duplicate_navigation_or_weight(self):
        from automation.engineering_context.discovery import build_discovery, knowledge_tree, search

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "machine-readable/discovery"
            folder.mkdir(parents=True)
            (folder.parent / "catalog.yaml").write_text(
                "documents:\n"
                "  - id: left\n    kind: template\n    path: left.txt\n    status: active\n    applies_to: [all]\n"
                "  - id: right\n    kind: template\n    path: right.txt\n    status: active\n    applies_to: [all]\n", encoding="utf-8",
            )
            path = folder / "taxonomy.v1.json"
            topic = {"id": "test-topic", "title": "Audit routing", "aliases": ["receipt"], "artifacts": ["right", "left"]}
            path.write_text(json.dumps({"topics": [topic]}), encoding="utf-8")
            ordinary = build_discovery(root)
            path.write_text(json.dumps({"topics": [topic | {"artifacts": ["right", "left", "right"]}]}), encoding="utf-8")
            repeated = build_discovery(root)
            self.assertEqual(knowledge_tree(ordinary), knowledge_tree(repeated))
            self.assertEqual(search(ordinary, "receipt"), search(repeated, "receipt"))

    def test_discovery_requires_the_declared_spelling_of_existing_source_paths(self):
        from automation.engineering_context.discovery import build_discovery

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            machine.mkdir()
            folder = root / "Notes/Topics"
            folder.mkdir(parents=True)
            (folder / "Guide.md").write_text("# Guide\n", encoding="utf-8")
            for path in ("Notes/Topics/Guide.md", "Notes/topics/Guide.md", "Notes/Topics/GUIDE.md"):
                with self.subTest(path=path):
                    (machine / "catalog.yaml").write_text(
                        f"documents:\n  - id: guide\n    kind: template\n    path: {path}\n"
                        "    status: active\n    applies_to: [all]\n", encoding="utf-8",
                    )
                    if path == "Notes/Topics/Guide.md":
                        self.assertEqual(build_discovery(root)["documents"][0]["title"], "Guide")
                    else:
                        with self.assertRaises(ValueError) as rejected:
                            build_discovery(root)
                        self.assertIn(path, str(rejected.exception))

    def test_catalog_rejects_case_collisions_without_normalizing_visible_paths(self):
        from automation.engineering_context.discovery import read_catalog

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / "machine-readable/catalog.yaml"
            catalog.parent.mkdir()

            def row(uid, path):
                return (
                    f"  - id: {uid}\n"
                    "    kind: entrypoint\n"
                    f"    path: {path}\n"
                    "    status: active\n"
                    "    applies_to: [engineering-handbook]\n"
                )

            first = row("doc-guide", "notes/Guide.md")
            for uid, path, error in (
                ("doc-work", "notes/Guía-Work.md", None),
                ("doc-dot", "./notes/Guide.md", "noncanonical catalog path: ./notes/Guide.md"),
                ("doc-nested-dot", "notes/./Guide.md", "noncanonical catalog path: notes/./Guide.md"),
                ("doc-slash", "notes//Guide.md", "noncanonical catalog path: notes//Guide.md"),
                ("doc-trailing", "notes/Guide.md/", "noncanonical catalog path: notes/Guide.md/"),
                ("doc-other", "notes/.release-notes.v2.md", None),
                ("doc-other", "notes/Guide.md", "duplicate catalog identity: doc-other"),
                ("doc-guide", "notes/Else.md", "duplicate catalog identity: doc-guide"),
                ("doc-alias", "notes/guide.md", "case-colliding catalog paths: notes/Guide.md and notes/guide.md"),
            ):
                with self.subTest(uid=uid, path=path):
                    catalog.write_text("version: 1\ndocuments:\n" + first + row(uid, path), encoding="utf-8")
                    if error:
                        with self.assertRaises(ValueError) as rejected:
                            read_catalog(root)
                        self.assertEqual(str(rejected.exception), error)
                    else:
                        self.assertEqual([entry["path"] for entry in read_catalog(root)], ["notes/Guide.md", path])

            distinct_unicode_paths = ["notes/Straße.md", "notes/Strasse.md"]
            catalog.write_text(
                "version: 1\ndocuments:\n"
                + row("doc-street-a", distinct_unicode_paths[0])
                + row("doc-street-b", distinct_unicode_paths[1]),
                encoding="utf-8",
            )
            self.assertEqual([entry["path"] for entry in read_catalog(root)], distinct_unicode_paths)

    def test_catalog_governed_lifecycle_preserves_historical_and_other_kind_statuses(self):
        from automation.engineering_context.discovery import read_catalog

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "machine-readable/catalog.yaml"
            catalog.parent.mkdir()
            for kind, status in (
                ("reference", "actvie"), ("policy", "Active"), ("standard", "deprecated"),
                ("pattern", "archived"), ("playbook", "draft"), ("decision", "accepted"),
                ("implementation-plan", "accepted"), ("entrypoint", "project-specific"),
            ):
                with self.subTest(kind=kind, status=status):
                    catalog.write_text(
                        f"documents:\n  - id: fixture\n    kind: {kind}\n    path: fixture.md\n"
                        f"    status: {status}\n    applies_to: [handbook]\n", encoding="utf-8",
                    )
                    if status in {"actvie", "Active"}:
                        with self.assertRaisesRegex(ValueError, f"invalid governed catalog status: fixture: {status}"):
                            read_catalog(root)
                    else:
                        self.assertEqual(read_catalog(root)[0]["status"], status)

    def test_canonical_integrity_includes_paths_metadata_and_sources(self):
        from automation.engineering_context.discovery import check_integrity
        self.assertEqual(check_integrity(ROOT), [])
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "machine-readable").mkdir()
            (root / "machine-readable/catalog.yaml").write_text("version: 1\ndocuments:\n  - id: missing\n    kind: policy\n    path: policies/missing.md\n    status: active\n    applies_to: [all]\n")
            (root / "machine-readable/sources.yaml").write_text("sources:\n")
            self.assertTrue(any("missing" in issue for issue in check_integrity(root)))

    def test_integrity_rejects_noncanonical_bundle_include_spelling(self):
        from automation.codex.handbook_update import UpdateBlocked, local_bundle
        from automation.engineering_context.discovery import check_integrity

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            machine.mkdir()
            (machine / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            (machine / "sources.yaml").write_text("sources:\n", encoding="utf-8")
            (machine / "visual-directions.v1.json").write_text("{}", encoding="utf-8")
            folder = root / "Public notes"
            folder.mkdir()
            (folder / "Guía.txt").write_text("Inert documentation.\n", encoding="utf-8")
            skill = root / "agent-config/codex/skills/engineering-handbook/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("Inert skill.\n", encoding="utf-8")
            bundle = skill.with_name("bundle.json")
            visual = "machine-readable/visual-directions.v1.json"
            data = {"schema_version": 1, "skill_name": "engineering-handbook", "include": [visual]}

            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                for entry in ("Public notes/Guía.txt", ".", "./Public notes", "Public notes//", "Public notes/./Guía.txt"):
                    with self.subTest(entry=entry):
                        bundle.write_text(json.dumps({**data, "include": [visual, entry]}), encoding="utf-8")
                        problems = check_integrity(root)
                        if entry in ("Public notes/Guía.txt", "."):
                            self.assertEqual(problems, [])
                            self.assertIn("references/Public notes/Guía.txt", local_bundle(root))
                        else:
                            self.assertEqual(problems, ["noncanonical skill bundle include: " + entry])
                            with self.assertRaises(UpdateBlocked):
                                local_bundle(root)

    def test_source_references_resolve_each_declared_member(self):
        import shutil
        import subprocess
        from automation.engineering_context.discovery import check_integrity

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "sources.yaml").write_bytes((ROOT / "machine-readable/sources.yaml").read_bytes())
            fixtures = {
                "inline": ('sources: [src-madr, "src-madr",]\n', ""),
                "block": ("sources:\n  - 'src-madr'\n", ""),
                "scalar": ("sources: 'src-madr'\n", ""),
                "empty": ("sources: []\n", ""),
                "unknown-block": ("sources:\n  - evidence-madr\n", "evidence-madr"),
                "unknown-inline": ("sources: [src-madr, evidence-missing]\n", "evidence-missing"),
                "unknown-scalar": ("sources: evidence-scalar\n", "evidence-scalar"),
                "bad-shape": ("sources: {id: src-madr}\n", None),
                "bad-member": ("sources: [src-madr, , src-madr]\n", None),
                "blank": ("sources:\n", None),
                "duplicate": ("sources: src-madr\nsources: []\n", None),
                "unknown-prose": ("sources: []\n", "src-unregistered-prose"),
                "unknown-repeat": ("sources: [evidence-repeat, evidence-repeat]\n", "evidence-repeat"),
                "crlf-vertical-scalar": ("sources:\v 'src-madr'\v\n", ""),
                "crlf-bad-member": ("sources: [src-madr\vbad]\n", None),
            }
            source_docs = root / "standards"
            source_docs.mkdir()
            records, expected, expected_native = ["documents:\n"], [], []
            for uid, (declaration, problem) in fixtures.items():
                path = f"standards/{uid}.md"
                records.append(f"  - id: {uid}\n    kind: standard\n    path: {path}\n    status: active\n    applies_to: [all]\n")
                prose = "\nsrc-unregistered-prose\nsrc-unregistered-prose\n" if uid == "unknown-prose" else ""
                delimiter = "---\v" if uid.startswith("crlf-") else "---"
                (root / path).write_text(
                    f"{delimiter}\nid: {uid}\nkind: standard\nstatus: active\nowner: engineering\nversion: 1\n"
                    f"applies_to: [all]\n{declaration}last_verified: 2026-11-21\nreview_due: 2027-02-21\n{delimiter}\n# Fixture\n{prose}",
                    encoding="utf-8",
                    newline="\r\n" if uid.startswith("crlf-") else "\n",
                )
                if problem is None:
                    expected.append(f"invalid-source-references:{uid}")
                    expected_native.append(f"invalid-source-references:{uid}")
                elif problem:
                    expected.append(f"unknown source: {uid}:{problem}")
                    expected_native.append(f"unknown-source-id:{uid}:{problem}")
                    if uid == "unknown-prose":
                        expected_native.append(f"unknown-source-id:{uid}:{problem}")
            (root / "decisions").mkdir()
            (root / "decisions/legacy.md").write_text("---\nstatus: accepted\n---\n# Historical fixture\n", encoding="utf-8")
            records.append("  - id: legacy\n    kind: decision\n    path: decisions/legacy.md\n    status: accepted\n    applies_to: [all]\n")
            (registry / "catalog.yaml").write_text("".join(records), encoding="utf-8")
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            visual = "machine-readable/visual-directions.v1.json"
            (root / visual).write_text("{}", encoding="utf-8")
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook", "include": [visual]}), encoding="utf-8")
            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                self.assertCountEqual(check_integrity(root), expected)

            shell = shutil.which("pwsh") or shutil.which("powershell")
            if shell:
                script = Path("automation/handbook/check-integrity.ps1")
                (root / script.parent).mkdir(parents=True)
                shutil.copyfile(ROOT / script, root / script)
                run = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)],
                                     capture_output=True, text=True, timeout=30)
                self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
                self.assertCountEqual([line[6:] for line in run.stdout.splitlines() if line.startswith("ERROR ")], expected_native)

    def test_powershell_integrity_reads_utf8_catalog_paths(self):
        import shutil
        import subprocess

        shells = [path for name in ("pwsh", "powershell") if (path := shutil.which(name))]
        if not shells:
            self.skipTest("PowerShell is unavailable")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            docs = root / "standards"
            docs.mkdir()
            machine = root / "machine-readable"
            machine.mkdir()
            catalog = ["documents:\n"]
            for uid, name in (("std-accented", "Café y revisión.md"), ("std-hanzi", "发布 检查.md")):
                (docs / name).write_text(
                    f"---\nid: {uid}\nkind: standard\nstatus: active\nowner: engineering\n"
                    "version: 0.1\napplies_to: [fixture]\nsources: []\n"
                    "last_verified: 2026-01-15\nreview_due: 2028-01-01\n---\n\n# Fixture\n",
                    encoding="utf-8",
                )
                catalog.append(f"  - id: {uid}\n    kind: standard\n    path: standards/{name}\n"
                               "    status: active\n    applies_to: [fixture]\n")
            (machine / "sources.yaml").write_text("sources:\n", encoding="utf-8")
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook",
                                          "include": ["standards"]}), encoding="utf-8")
            script = Path("automation/handbook/check-integrity.ps1")
            (root / script.parent).mkdir(parents=True)
            shutil.copyfile(ROOT / script, root / script)
            rows = "".join(catalog)
            for source, error in (
                (rows + "version: 1\n", None),
                ("documents: # open sequence\n    kind: standard\n", "catalog field outside documents at line 2"),
                (rows + "version: 1\n    path: standards/Ausente.md\n", "catalog field outside documents"),
            ):
                (machine / "catalog.yaml").write_text(source, encoding="utf-8")
                for shell in shells:
                    with self.subTest(shell=Path(shell).name, source=source):
                        result = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)],
                                                capture_output=True, text=True, errors="replace", timeout=30)
                        if error:
                            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                            self.assertIn(error, " ".join(result.stderr.split()))
                        else:
                            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                            self.assertEqual(result.stdout.strip(), "PASS handbook-integrity catalog=2 sources=0")

            for filename, catalog, sources in (
                ("catalog.yaml", rows.encode("utf-8") + b"# note \xff\n", b"sources:\n"),
                ("sources.yaml", rows.encode("utf-8"), b"sources:\n# note \xe2\x82"),
                ("sources.yaml", rows.encode("utf-8"), b"\xef\xbb\xbf\x80# note\nsources:\n"),
            ):
                (machine / "catalog.yaml").write_bytes(catalog)
                (machine / "sources.yaml").write_bytes(sources)
                for shell in shells:
                    with self.subTest(shell=Path(shell).name, filename=filename):
                        result = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)],
                                                capture_output=True, text=True, errors="replace", timeout=30)
                        self.assertEqual(result.returncode, 1)
                        self.assertIn("Invalid UTF-8 in registry", " ".join(result.stderr.split()))
                        self.assertIn(filename, result.stderr)

    def test_powershell_integrity_reports_short_markdown_by_document_kind(self):
        import shutil
        import subprocess

        shell = shutil.which("pwsh") or shutil.which("powershell")
        if not shell:
            self.skipTest("PowerShell is unavailable")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "sources.yaml").write_text("sources:\n", encoding="utf-8")
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook",
                                          "include": ["docs"]}), encoding="utf-8")
            script = Path("automation/handbook/check-integrity.ps1")
            (root / script.parent).mkdir(parents=True)
            shutil.copyfile(ROOT / script, root / script)
            (root / "docs").mkdir()
            records = ["documents:\n"]
            for name, kind, content in (
                ("heading", "entrypoint", "# Start here"),
                ("empty-intro", "entrypoint", ""),
                ("short-policy", "policy", "# Missing metadata"),
                ("empty-policy", "policy", ""),
            ):
                relative = f"docs/{name}.md"
                (root / relative).write_text(content, encoding="utf-8")
                records.append(f"  - id: {name}\n    kind: {kind}\n    path: {relative}\n"
                               "    status: active\n    applies_to: [all]\n")
            (registry / "catalog.yaml").write_text("".join(records), encoding="utf-8")
            run = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            self.assertEqual(run.stderr, "")
            self.assertCountEqual([line for line in run.stdout.splitlines() if line.startswith("ERROR ")], [
                "ERROR missing-frontmatter:short-policy:docs/short-policy.md",
                "ERROR missing-frontmatter:empty-policy:docs/empty-policy.md",
            ])
            self.assertIn("FAIL handbook-integrity errors=2", run.stdout)

    def test_source_review_dates_are_calendar_dates_in_order(self):
        import shutil
        import subprocess
        from automation.engineering_context.discovery import check_integrity

        cases = (
            ("quoted-leap-day", "'2000-02-29'", '"2000-02-29"'),
            ("future", "2096-02-29", "2096-03-01"),
            ("bad-verified", "2100-02-29", "2100-03-01"),
            ("bad-due", "2024-02-29", "2024-04-31"),
            ("compact", "20240229", "2024-03-01"),
            ("reversed", "2026-01-01", "2025-12-31"),
        )
        expected = [
            "invalid-source-date:bad-verified:last_verified", "invalid-source-date:bad-due:review_due",
            "invalid-source-date:compact:last_verified", "source-review-precedes-verification:reversed",
        ]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            record = (
                "  - id: {}\n    title: Date fixture\n    tier: A\n    kind: reference\n"
                "    url: https://example.invalid\n    canonical_language: en\n    applies_to: [all]\n"
                "    status: active\n    last_verified: {}\n    review_due: {}\n"
                "    volatility: low\n    reuse: link\n"
            )
            (registry / "sources.yaml").write_text("sources:\n" + "".join(record.format(*row) for row in cases), encoding="utf-8")
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            visual = "machine-readable/visual-directions.v1.json"
            (root / visual).write_text("{}", encoding="utf-8")
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook", "include": [visual]}), encoding="utf-8")
            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                self.assertCountEqual(check_integrity(root), expected)

            shell = shutil.which("pwsh") or shutil.which("powershell")
            if shell:
                script = Path("automation/handbook/check-integrity.ps1")
                (root / script.parent).mkdir(parents=True)
                shutil.copyfile(ROOT / script, root / script)
                run = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)],
                                     capture_output=True, text=True, timeout=30)
                self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
                self.assertCountEqual([line[6:] for line in run.stdout.splitlines() if line.startswith("ERROR ")], expected)

    def test_source_registry_requires_top_level_header(self):
        from automation.engineering_context.discovery import check_integrity

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            visual = "machine-readable/visual-directions.v1.json"
            (root / visual).write_text("{}", encoding="utf-8")
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook", "include": [visual]}), encoding="utf-8")
            missing = "source registry root not found: sources"
            repeated = "duplicate source registry root: sources"
            cases = (
                ("", [missing]), ("other:\n", [missing]), ("  sources:\n", [missing]), ("sources: []\n", [missing]),
                ("# a comment\nSoUrCeS: \t\n", []), ("\ufeffSOURCES:\n", []),
                ("sources:\nsources:\n", [repeated]),
                ("\ufeffSoUrCeS:\n# comment\nsources:\t\n", [repeated]),
            )
            for header, expected in cases:
                with self.subTest(header=header), patch("automation.engineering_context.discovery.load_visual_catalog"):
                    (registry / "sources.yaml").write_text(header, encoding="utf-8")
                    self.assertEqual(check_integrity(root), expected)

    def test_source_registry_requires_nonblank_url(self):
        from automation.engineering_context.discovery import check_integrity

        values = {
            "spaces": " \t ", "empty-quotes": '""', "quoted-spaces": "' \t '",
            "quoted-url": "'https://example.invalid/#section'", "nonblank": "local-reference",
            "comment-only": "# omitted URL", "empty-comment": '\"\" # omitted URL',
            "blank-with-comment": "' \t ' # omitted URL",
            "fragment-comment": "https://example.invalid/#section # citation",
            "quoted-fragment-comment": "'https://example.invalid/#section' # citation",
        }
        record = (
            "  - id: {}\n    title: Reference\n    tier: A\n    kind: reference\n"
            "    url: {}\n    canonical_language: en\n    applies_to: [all]\n"
            "    status: active\n    last_verified: 2026-03-15\n    review_due: 2027-03-15\n"
            "    volatility: low\n    reuse: link\n"
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            (registry / "sources.yaml").write_text(
                "sources:\n" + "".join(record.format(key, value) for key, value in values.items()), encoding="utf-8"
            )
            visual = "machine-readable/visual-directions.v1.json"
            (root / visual).write_text("{}", encoding="utf-8")
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook", "include": [visual]}), encoding="utf-8")
            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                self.assertEqual(check_integrity(root), [
                    "source missing fields: spaces: url", "source missing fields: empty-quotes: url",
                    "source missing fields: quoted-spaces: url",
                    "source missing fields: comment-only: url", "source missing fields: empty-comment: url",
                    "source missing fields: blank-with-comment: url",
                ])

    def test_source_registry_rejects_repeated_known_fields_in_each_entry(self):
        import shutil
        import subprocess
        from automation.engineering_context.discovery import check_integrity

        row = (
            "  - id: src-test\n    tier: A\n    url: https://example.invalid\n"
            "    title: Fixture\n    kind: reference\n    canonical_language: en\n"
            "    applies_to: [all]\n    status: active\n    last_verified: 2024-02-29\n"
            "    review_due: 2025-02-28\n    volatility: low\n    reuse: link\n    version: 1\n"
        )
        duplicate = (
            "    tier: U\n    URL:\n    url: https://example.invalid/other\n    id: src-shadow\n"
            "    review_due: 2100-04-31\n    version: 0\n    fixture_only: first\n"
            "    fixture_only: second\n    fixture_nested:\n      last_verified: inert\n"
        )
        expected = [f"duplicate-source-field:src-test:{key}" for key in ("id", "review_due", "tier", "url", "version")]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "catalog.yaml").write_text("documents:\n", encoding="utf-8")
            rows = row.replace("  - id: src-test\n", "  - id: src-test\n" + duplicate)
            rows += row.replace("  - id: src-test\n", "  - id: src-valid\n")
            for uid, volatility in (("src-quoted", "'medium' # review choice"), ("src-typo", "hihg"),
                                    ("src-list", "[low]")):
                rows += row.replace("src-test", uid).replace("volatility: low", "volatility: " + volatility)
            expected.extend(["invalid-source-volatility:src-typo", "invalid-source-volatility:src-list"])
            (registry / "sources.yaml").write_bytes(("sources:\n" + rows).replace("\n", "\r\n").encode("utf-8"))
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            visual = "machine-readable/visual-directions.v1.json"
            (root / visual).write_text("{}", encoding="utf-8")
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook", "include": [visual]}), encoding="utf-8")
            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                self.assertCountEqual(check_integrity(root), expected)

            shell = shutil.which("pwsh") or shutil.which("powershell")
            if shell:
                script = Path("automation/handbook/check-integrity.ps1")
                (root / script.parent).mkdir(parents=True)
                shutil.copyfile(ROOT / script, root / script)
                run = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)],
                                     capture_output=True, text=True, timeout=30)
                self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
                self.assertCountEqual([line[6:] for line in run.stdout.splitlines() if line.startswith("ERROR ")], expected)

    def test_active_governed_review_dates_are_calendar_dates_without_expiry(self):
        import shutil
        import subprocess
        from automation.engineering_context.discovery import check_integrity

        cases = (
            ("bad-day", "active", "2100-02-29", "2100-03-01"),
            ("bad-due", "active", "2024-02-29", "2024-04-31"),
            ("reversed", "active", "2026-01-01", "2025-12-31"),
            ("empty", "active", "", "''"),
            ("overdue", "active", "'2000-02-29'", '"2000-02-29"'),
            ("retired", "retired", "older-unknown", "older-unknown"),
        )
        expected = [
            "invalid-document-date:bad-day:last_verified", "invalid-document-date:bad-due:review_due",
            "document-review-precedes-verification:reversed", "invalid-document-date:empty:last_verified",
            "invalid-document-date:empty:review_due",
        ]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "sources.yaml").write_text("sources:\n", encoding="utf-8")
            (root / "policies").mkdir()
            records = ["documents:\n"]
            for uid, status, verified, due in cases:
                relative = f"policies/{uid}.md"
                records.append(f"  - id: {uid}\n    kind: policy\n    path: {relative}\n"
                               f"    status: {status}\n    applies_to: [all]\n")
                (root / relative).write_text(
                    f"---\nid: {uid}\nkind: policy\nstatus: {status}\nowner: engineering\nversion: 1\n"
                    f"applies_to: [all]\nsources: []\nlast_verified: {verified}\nreview_due: {due}\n---\n# Fixture\n",
                    encoding="utf-8",
                )
            adr = root / "decisions/legacy.md"
            adr.parent.mkdir()
            adr.write_text("---\nstatus: superseded\n---\n# Legacy decision\n", encoding="utf-8")
            records.append("  - id: legacy\n    kind: decision\n    path: decisions/legacy.md\n"
                           "    status: superseded\n    applies_to: [all]\n")
            (registry / "catalog.yaml").write_text("".join(records), encoding="utf-8")
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            visual = "machine-readable/visual-directions.v1.json"
            (root / visual).write_text("{}", encoding="utf-8")
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook",
                                          "include": [visual]}), encoding="utf-8")
            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                self.assertCountEqual(check_integrity(root), expected)
            shell = shutil.which("pwsh") or shutil.which("powershell")
            if shell:
                script = Path("automation/handbook/check-integrity.ps1")
                (root / script.parent).mkdir(parents=True)
                shutil.copyfile(ROOT / script, root / script)
                result = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)],
                                        capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertCountEqual([line[6:] for line in result.stdout.splitlines() if line.startswith("ERROR ")],
                                      expected)

    def test_compiled_discovery_uses_one_catalog_read_per_build(self):
        from automation.engineering_context.canonical import stable_hash
        from automation.engineering_context.discovery import build_discovery
        from automation.engineering_context.handbook_compile import verified_compiled_payloads

        catalog = ROOT / "machine-readable" / "catalog.yaml"
        target = ROOT / "machine-readable" / "compiled"
        original = Path.read_text
        catalog_hash = stable_hash(original(catalog, encoding="utf-8"))
        reads: list[Path] = []

        def watch(path, *args, **kwargs):
            if path == catalog:
                reads.append(path)
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", watch):
            payloads, problems = verified_compiled_payloads(ROOT, target)
        self.assertEqual(problems, [])
        self.assertEqual(reads, [catalog])
        self.assertEqual(payloads["discovery.json"]["catalog_source_hash"], catalog_hash)

        reads.clear()
        with patch.object(Path, "read_text", watch):
            direct = build_discovery(ROOT)
        self.assertEqual(reads, [catalog])
        self.assertEqual(direct["catalog_source_hash"], catalog_hash)

    def test_integrity_compares_active_governed_scope_as_a_set(self):
        from automation.engineering_context.discovery import check_integrity, read_catalog

        hook = "ref-coding-agent-hook-isolation"
        donor = "ref-internal-ui-pwa-donor-audit"
        config = "cfg-codex-global-agents"
        decision = "adr-0004-owner-authorized-compact-role-pods"
        records = {row["id"]: row for row in read_catalog(ROOT) if row["id"] in (hook, donor, config, decision)}
        for uid in (hook, donor):
            records[uid]["applies_to"].reverse()
        for uid in (config, decision):
            records[uid]["applies_to"] = ["catalog-only-scope"]
        with patch("automation.engineering_context.discovery.read_catalog", return_value=list(records.values())):
            self.assertEqual(check_integrity(ROOT), [])
            records[hook]["applies_to"].remove("agent-plugins")
            records[donor]["applies_to"].remove("pwa")
            records[donor]["applies_to"].append("user-facing-web-surfaces")
            self.assertCountEqual(check_integrity(ROOT), [
                f"metadata mismatch: {hook}:applies_to",
                f"metadata mismatch: {donor}:applies_to",
            ])

    def test_declared_taxonomy_schema_is_validated_without_requiring_a_legacy_version(self):
        from automation.engineering_context.discovery import build_discovery

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "machine-readable/discovery/taxonomy.v1.json"
            path.parent.mkdir(parents=True)
            self.assertEqual(build_discovery(root)["topics"], [])

            topic = {"id": "local-group", "title": "Local group", "artifacts": [],
                     "aliases": ["local"], "editor_note": "keep"}
            valid = {"topics": [topic]}
            for registry in (valid, {"schema": "discovery-taxonomy/v1", **valid}):
                with self.subTest(registry=registry):
                    path.write_text(json.dumps(registry), encoding="utf-8")
                    self.assertEqual(build_discovery(root)["topics"], [topic])

            for schema in ("discovery-taxonomy/v2", "", None, False, 1, ["discovery-taxonomy/v1"]):
                with self.subTest(schema=schema):
                    path.write_text(json.dumps({"schema": schema, **valid}), encoding="utf-8")
                    with self.assertRaises(ValueError) as invalid:
                        build_discovery(root)
                    self.assertEqual(
                        str(invalid.exception),
                        "taxonomy.v1.json: unsupported schema (expected discovery-taxonomy/v1)",
                    )

    def test_taxonomy_edge_shapes_are_checked_before_amendment_and_graph_projection(self):
        from automation.engineering_context.discovery import build_discovery

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "machine-readable/discovery/taxonomy.v1.json"
            path.parent.mkdir(parents=True)
            topic = {"id": "fixture", "title": "Fixture", "artifacts": []}
            other = {"id": "other", "title": "Other", "artifacts": []}
            edge = {"from": "topic:fixture", "to": "topic:other", "type": "related"}
            for edges, error in (
                ({}, "edges must be a list"),
                ("", "edges must be a list"),
                ([edge, None], "edges[1] must be an object"),
                ([{"to": "topic:other", "type": "related"}], "edges[0].from must be a string"),
                ([{**edge, "type": []}], "edges[0].type must be a string"),
            ):
                with self.subTest(edges=edges):
                    path.write_text(json.dumps({"topics": [topic, other], "edges": edges}), encoding="utf-8")
                    with self.assertRaises(ValueError) as failed:
                        build_discovery(root)
                    self.assertEqual(str(failed.exception), "taxonomy.v1.json: " + error)

            path.write_text(json.dumps({"topics": [topic, other], "edges": [edge, {**edge, "note": "context"}]}), encoding="utf-8")
            self.assertEqual(build_discovery(root)["edges"], [edge])

    def test_complete_catalog_id_precedes_lexical_matches_among_visible_documents(self):
        from automation.engineering_context.discovery import search

        def document(uid, terms, status="active"):
            return {"id": uid, "title": uid, "path": f"{uid}.md", "kind": "reference",
                    "status": status, "excerpt": "", "amended_by": [], "length": sum(terms.values()),
                    "terms": terms}

        index = {"documents": [document("change", {"change": 1, "other": 7}),
                               document("changes", {"change": 8}),
                               document("the", {"other": 1}, status="superseded")]}
        lexical = search(index, "change.")
        self.assertEqual([hit["id"] for hit in lexical], ["changes", "change"])
        self.assertEqual(search(index, "  CHANGE ", limit=1), lexical[1:])
        self.assertEqual(search(index, "the"), [])
        archived = search(index, "the", historical=True)
        self.assertEqual([(hit["id"], hit["score"], hit["matched_terms"]) for hit in archived],
                         [("the", 0.0, [])])

    def test_taxonomy_topics_require_typed_fields_and_catalog_members(self):
        from automation.engineering_context.discovery import build_discovery

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "machine-readable/discovery/taxonomy.v1.json"
            path.parent.mkdir(parents=True)
            first = {"id": "topic-one", "title": "One", "artifacts": [], "optional_note": "retain"}
            second = {"id": "topic-two", "title": "Two", "artifacts": [], "aliases": [""]}
            for topics, diagnostic in (
                ({}, "topics must be a list"),
                ([first, False], "topics[1] must be an object"),
                ([{**first, "id": " "}], "topics[0].id must be a nonblank string"),
                ([{**first, "title": 1}], "topics[0].title must be a nonblank string"),
                ([{**first, "artifacts": ""}], "topics[0].artifacts must be a list"),
                ([{**first, "artifacts": [False]}], "topics[0].artifacts[0] must be a string"),
                ([{**first, "aliases": {"alias": "not a list"}}], "topics[0].aliases must be a list"),
                ([{**first, "aliases": ["alias", False]}], "topics[0].aliases[1] must be a string"),
                ([{**first, "match_all": "wide match"}], "topics[0].match_all must be a list"),
                ([{**first, "match_all": ["de la"]}], "topics[0].match_all[0] needs at least two distinct search terms"),
                ([{**first, "match_all": ["model model"]}], "topics[0].match_all[0] needs at least two distinct search terms"),
                ([{**first, "match_exact": ["de la"]}], "topics[0].match_exact[0] needs at least two distinct search terms"),
                ([{**first, "match_exact": "one topic"}], "topics[0].match_exact must be a list"),
                ([{**first, "ambiguous_terms": ["two terms"]}], "topics[0].ambiguous_terms[0] needs one normalized search term"),
                ([{**first, "match_query": []}], "topics[0].match_query: rule condition must have exactly one operator"),
                ([{**first, "match_query": {"all": [{"path": "docs/"}]}}],
                 "topics[0].match_query: query condition cannot inspect paths"),
                ([{**first, "exclude_query": {"text": "review"}}], "topics[0].exclude_query requires match_query"),
                ([{**first, "unless_clause": "schema-change"}], "topics[0].unless_clause requires match_query"),
                ([{**first, "single_request_except": {"text": "omit"}}],
                 "topics[0].single_request_except requires match_query"),
                ([{**first, "match_query": {"text": "review"}, "single_request_except": {"path": "db/"}}],
                 "topics[0].single_request_except: query condition cannot inspect paths"),
                ([{**first, "match_query": {"text": "review"}, "unless_clause": "migration-path"}],
                 "topic-one.unless_clause requires a known clause-scoped rule"),
                ([{**first, "match_query": {"text": "review"}, "exclude_query": {"any": []}}],
                 "topics[0].exclude_query: any requires nonempty conditions"),
                ([{**first, "match_query": {"text": "review"}, "aliases": ["review"]}],
                 "topics[0].match_query cannot be combined with lexical shortcuts"),
                ([{**first, "match_clause": []}], "topic-one.match_clause requires a known clause-scoped rule"),
                ([{**first, "match_clause": "unknown"}], "topic-one.match_clause requires a known clause-scoped rule"),
            ):
                with self.subTest(topics=topics):
                    path.write_text(json.dumps({"topics": topics}), encoding="utf-8")
                    with self.assertRaises(ValueError) as failure:
                        build_discovery(root)
                    self.assertEqual(str(failure.exception), "taxonomy.v1.json: " + diagnostic)

            path.write_text(json.dumps({"topics": [{**first, "artifacts": ["topic:topic-two"]}, second]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid discovery edge:"):
                build_discovery(root)
            path.write_text(json.dumps({"topics": [second, first]}), encoding="utf-8")
            self.assertEqual(build_discovery(root)["topics"], [second, first])

            path.write_text(json.dumps({"topics": [{**first, "match_clause": "paths"}]}), encoding="utf-8")
            rules = {"schema": "discovery-rules/v1", "rules": [
                {"id": "paths", "when": {"path": "example"}, "emit": ["risk:example"]}]}
            (path.parent / "rules.v1.json").write_text(json.dumps(rules), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "requires a known clause-scoped rule"):
                build_discovery(root)

    def test_search_amendments_use_the_same_distinct_relationships_as_the_graph(self):
        from automation.engineering_context.discovery import build_discovery, search

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "machine-readable" / "discovery"
            registry.mkdir(parents=True)
            catalog = ["documents:"]
            statuses = (("target", "active"), ("prior", "active"), ("later", "active"), ("z-pending", "proposed"))
            for uid, status in statuses:
                name = f"{uid}.md"
                (root / name).write_text(f"# {uid} record\n", encoding="utf-8")
                catalog.extend((f"  - id: {uid}", "    kind: entrypoint", f"    path: {name}",
                                f"    status: {status}", "    applies_to: [all]"))
            (registry.parent / "catalog.yaml").write_text("\n".join(catalog) + "\n", encoding="utf-8")
            first = {"from": "prior", "to": "target", "type": "amends"}
            second = {"from": "later", "to": "target", "type": "amends"}
            pending = {"from": "z-pending", "to": "target", "type": "amends"}
            (registry / "taxonomy.v1.json").write_text(
                json.dumps({"edges": [pending, first, second, dict(first, editor_note="same relationship")]}),
                encoding="utf-8",
            )
            index = build_discovery(root)
            exact = search(index, "target", limit=1)[0]
            self.assertEqual(exact["id"], "target")
            self.assertEqual(exact["amended_by"], ["later", "prior"])
            with_history = search(index, "target", limit=1, historical=True)[0]
            self.assertEqual(with_history["amended_by"], ["later", "prior", "z-pending"])
            self.assertEqual([edge for edge in index["edges"] if edge["type"] == "amends"], [second, first, pending])

    def test_document_title_after_leading_root_fences(self):
        from automation.engineering_context.discovery import build_discovery, search

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            machine.mkdir()
            (machine / "catalog.yaml").write_text(
                "documents:\n  - id: sample-guide\n    kind: entrypoint\n"
                "    path: guide.md\n    status: active\n    applies_to: [all]\n", encoding="utf-8",
            )
            for body, expected in (
                ("---\nlabel: sample\n--- \t\n\n   ~~~~md\n# Example\n~~~\n# Still code\n~~~~~\n# Guide\n", "Guide"),
                ("```\n# Example\n```\n\n~~~\n# Another example\n~~~\n# Guide\n", "Guide"),
                ("~~~\n# Example\n", "sample guide"),
                ("``` a`b\n# Guide\n", "Guide"),
                ("1. Example\n\n   ```text\n   sample\n# Next section\n", "Next section"),
            ):
                with self.subTest(body=body):
                    (root / "guide.md").write_text(body, encoding="utf-8")
                    hits = search(build_discovery(root), "sample-guide", limit=1)
                    self.assertEqual(hits[0]["title"], expected)

    def test_document_title_after_initial_prose_and_root_fence(self):
        from automation.engineering_context.discovery import build_discovery, search

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            machine.mkdir()
            (machine / "catalog.yaml").write_text(
                "documents:\n  - id: preface-proof\n    kind: entrypoint\n"
                "    path: guide.md\n    status: active\n    applies_to: [all]\n", encoding="utf-8",
            )
            for body, expected in (
                ("Ordinary introduction.\n~~~text\n# Example\n~~~\n# Guide\n", "Guide"),
                ("Notice.\nSecond line.\n\n````md\n# Hidden\n```\n# Still hidden\n  ````\n# Guide\n", "Guide"),
                ("Preface.\n```\n# Hidden at EOF\n", "preface proof"),
                ("Preface.\n\n  ~~~~md\n# Still visible\n~~~\n# Code here\n  ~~~~\n# Afterward\n", "Still visible"),
                ("Preface.\n\n1. Item\n\n   ```text\n   Sample\n# Outside the list\n", "Outside the list"),
                ("Preface.\n\n<pre>\n```\n</pre>\n\n# Outside HTML\n", "Outside HTML"),
                ("Preface.\n\n   # Later indented\n\n# Ordinary search title\n", "Ordinary search title"),
            ):
                with self.subTest(body=body):
                    (root / "guide.md").write_text(body, encoding="utf-8")
                    hits = search(build_discovery(root), "preface-proof", limit=1)
                    self.assertEqual(hits[0]["title"], expected)

    def test_leading_indented_atx_document_title(self):
        from automation.engineering_context.discovery import build_discovery, search

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            machine.mkdir()
            (machine / "catalog.yaml").write_text(
                "documents:\n  - id: heading-proof\n    kind: entrypoint\n"
                "    path: guide.md\n    status: active\n    applies_to: [all]\n", encoding="utf-8",
            )
            for prefix, line, heading in (
                ("", "  # First heading\n", "First heading"),
                ("", "# Section ###\n", "Section"),
                ("", "   # Guide C#\t##### \t\n", "Guide C#"),
                ("", "# Literal \\###\n", "Literal \\###"),
                ("", "# Ending\u00a0###\n", "Ending\u00a0###"),
                ("", "# \u00a0 ###\n", "Later heading"),
                ("", "# \u00a0###\n", "###"),
                ("---\nlabel: sample\n---\n\n~~~\n# Example\n~~~\n", "   # Start here\n", "Start here"),
                ("", "    # Indented code\n", "Later heading"),
                ("- Example\n\n", "  # Inside list\n", "Later heading"),
                ("Introductory prose.\n\n", "  # Following heading\n", "Later heading"),
            ):
                with self.subTest(prefix=prefix, line=line):
                    (root / "guide.md").write_text(prefix + line + "\n# Later heading\n", encoding="utf-8")
                    hits = search(build_discovery(root), "heading-proof", limit=1)
                    self.assertEqual(hits[0]["title"], heading)

    def test_empty_atx_heading_does_not_become_document_title(self):
        from automation.engineering_context.discovery import build_discovery, search

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            machine = root / "machine-readable"
            machine.mkdir()
            (machine / "catalog.yaml").write_text(
                "documents:\n  - id: heading-fixture\n    kind: entrypoint\n"
                "    path: heading.md\n    status: active\n    applies_to: [all]\n", encoding="utf-8",
            )
            for text, title in (
                ("#\nParagraph\n\n# Actual heading\n", "Actual heading"),
                ("# \t \nParagraph\n", "heading fixture"),
                ("# ###\nParagraph\n", "heading fixture"),
                ("#\t## Real content\n", "## Real content"),
                ("# \u00a0Résumé conservé\n", "Résumé conservé"),
                ("# \u202fÉtendue conservée\n", "Étendue conservée"),
                ("# \u00a0###\n\n# Suite\n", "###"),
            ):
                with self.subTest(text=text):
                    (root / "heading.md").write_text(text, encoding="utf-8")
                    hits = search(build_discovery(root), "heading-fixture", limit=1)
                    self.assertEqual(hits[0]["title"], title)

    def test_all_catalog_entries_and_spanish_alias_search(self):
        from automation.engineering_context.discovery import build_discovery, search
        index = build_discovery(ROOT)
        self.assertGreater(len(index["documents"]), 125)
        hits = search(index, "invocación subagentes", limit=10)
        self.assertIn("pb-agent-runtime-routing", {hit["id"] for hit in hits})
        self.assertTrue(all(hit["status"] not in {"superseded", "retired"} for hit in hits))
        self.assertEqual(search(index, "zxqvnotarealword"), [])

    def test_discovery_navigation_and_search_use_the_same_markdown_read(self):
        from automation.engineering_context.discovery import build_discovery, search

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            catalog = root / "machine-readable/catalog.yaml"
            catalog.parent.mkdir()
            source = root / "docs/current.MD"
            source.parent.mkdir()
            first = "# Copperkestrel title\n\n[Old target](earlier.md#old)\n"
            second = "# Silvermagpie title\n\n[New target](later.md#new)\n"
            source.write_text(first, encoding="utf-8")
            records = ["documents:\n"]
            for uid, doc in (("doc-current", source), ("doc-earlier", source.with_name("earlier.md")),
                             ("doc-later", source.with_name("later.md"))):
                if doc != source:
                    doc.write_text(f"# {uid}\n", encoding="utf-8")
                records.append(f"  - id: {uid}\n    kind: entrypoint\n    path: {doc.relative_to(root).as_posix()}\n"
                               "    status: active\n    applies_to: [all]\n")
            catalog.write_text("".join(records), encoding="utf-8")
            stable = build_discovery(root)

            original = Path.read_text
            reads = []

            def read_and_replace(path, *args, **kwargs):
                text = original(path, *args, **kwargs)
                if path == source:
                    reads.append(text)
                    if len(reads) == 1:
                        replacement = source.with_name("replacement.txt")
                        replacement.write_text(second, encoding="utf-8")
                        replacement.replace(source)
                return text

            with patch.object(Path, "read_text", read_and_replace):
                captured = build_discovery(root)
            self.assertEqual(reads, [first])
            self.assertEqual(captured, stable)
            self.assertEqual(search(captured, "Copperkestrel")[0]["id"], "doc-current")
            self.assertEqual(captured["edges"], [{"from": "doc-current", "to": "doc-earlier", "type": "related"}])
            self.assertEqual(build_discovery(root)["edges"],
                             [{"from": "doc-current", "to": "doc-later", "type": "related"}])

    def test_frontmatter_identity_is_unique_across_governed_and_decision_markdown(self):
        for suffix in (".md", ".MD"):
            with self.subTest(suffix=suffix):
                self._check_frontmatter_identity_in_markdown(suffix)

    def _check_frontmatter_identity_in_markdown(self, suffix):
        import shutil
        import subprocess
        from automation.engineering_context.discovery import build_discovery, check_integrity
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "sources.yaml").write_text("sources:\n", encoding="utf-8")
            visual = "machine-readable/visual-directions.v1.json"
            (root / visual).write_text("{}", encoding="utf-8")
            bundle = root / "agent-config/codex/skills/engineering-handbook/bundle.json"
            bundle.parent.mkdir(parents=True)
            bundle.write_text(json.dumps({"schema_version": 1, "skill_name": "engineering-handbook",
                                          "include": [visual]}), encoding="utf-8")
            entries = (
                ("policy-fixture", "policy", f"policies/fixture{suffix}", "active",
                 "---\nid: policy-fixture\nkind: policy\nstatus: superseded\nstatus: active\nowner: engineering\n"
                 "version: 1\napplies_to:\n  - all\nsources: []\nsources: []\nlast_verified: 2026-11-21\n"
                 f"review_due: 2027-02-21\n---\n# Policy\n\n[Legacy ADR](../decisions/legacy{suffix})\n"),
                ("legacy-adr", "decision", f"decisions/legacy{suffix}", "superseded",
                 "---\nstatus: superseded\n---\n# Legacy ADR\n"),
                ("entry-fixture", "entrypoint", "docs/ordinary.md", "active",
                 "---\nstatus: draft\nstatus: active\n---\n# Ordinary Markdown\n"),
            )
            catalog = ["documents:\n"]
            for uid, kind, relative, status, body in entries:
                path = root / relative
                path.parent.mkdir()
                path.write_text(body, encoding="utf-8")
                catalog.append(f"  - id: {uid}\n    kind: {kind}\n    path: {relative}\n"
                               f"    status: {status}\n    applies_to: [all]\n")
            (registry / "catalog.yaml").write_text("".join(catalog), encoding="utf-8")
            expected = ["duplicate-frontmatter-identity:policy-fixture:status", "invalid-source-references:policy-fixture"]
            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                self.assertCountEqual(check_integrity(root), expected)
            with self.assertRaisesRegex(ValueError, expected[0]):
                build_discovery(root)
            with self.assertRaisesRegex(ValueError, expected[0]):
                compile_handbook(root, registry / "compiled")

            shell = shutil.which("pwsh") or shutil.which("powershell")
            if shell:
                script = Path("automation/handbook/check-integrity.ps1")
                (root / script.parent).mkdir(parents=True)
                shutil.copyfile(ROOT / script, root / script)
                check = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-File", str(root / script)],
                                       capture_output=True, text=True, timeout=30)
                self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
                self.assertCountEqual([line[6:] for line in check.stdout.splitlines() if line.startswith("ERROR ")],
                                      expected)

            policy = root / entries[0][2]
            policy.write_text(entries[0][4].replace("status: superseded\n", "").replace("sources: []\n", "", 1),
                              encoding="utf-8")
            unit = {"id": "unit-source-fixture", "source": "policy-fixture", "force": "must", "type": "constraint",
                    "text": "Review this local fixture.", "activate_when": ["intent:review"],
                    "covers": [], "phase": ["planning"]}
            with policy.open("a", encoding="utf-8") as stream:
                stream.write("\n" + chr(96) * 3 + "json agent-context\n" + json.dumps({"units": [unit]})
                             + "\n" + chr(96) * 3 + "\n")
            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                self.assertEqual(check_integrity(root), [])
            build = compile_handbook(root, registry / "compiled")
            self.assertIn("planning.json", build.changed_files)
            planning = json.loads((registry / "compiled/planning.json").read_text(encoding="utf-8"))
            self.assertEqual([row["id"] for row in planning["units"]], ["unit-source-fixture"])
            self.assertIn({"from": "policy-fixture", "to": "legacy-adr", "type": "related"},
                          build_discovery(root)["edges"])

            decision = root / entries[1][2]
            decision.write_text(entries[1][4].replace("status: superseded", "status: accepted\nstatus: superseded"),
                                encoding="utf-8")
            decision_problem = "duplicate-frontmatter-identity:legacy-adr:status"
            with patch("automation.engineering_context.discovery.load_visual_catalog"):
                self.assertEqual(check_integrity(root), [decision_problem])
            with self.assertRaisesRegex(ValueError, decision_problem):
                compile_handbook(root, registry / "compiled")


    def test_governed_prose_cannot_be_indexed_under_a_conflicting_catalog_identity(self):
        from automation.engineering_context.discovery import build_discovery, search
        from automation.engineering_context.handbook_compile import compile_handbook

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "catalog.yaml").write_text(
                "documents:\n  - id: pol-note\n    kind: policy\n    path: policies/note.MD\n"
                "    status: active\n    applies_to: [all]\n", encoding="utf-8")
            doc = root / "policies/note.MD"
            doc.parent.mkdir()
            prose = ("---\nid: pol-note\nkind: policy\nstatus: active\nowner: engineering\nversion: 1\n"
                     "applies_to: [all]\nsources: []\nlast_verified: 2026-11-21\nreview_due: 2027-02-21\n"
                     "---\n# Prose policy\n")
            doc.write_text(prose, encoding="utf-8")
            self.assertEqual(search(build_discovery(root), "pol-note")[0]["id"], "pol-note")
            quoted = prose.replace("id: pol-note", 'id: "pol-note"').replace("status: active", "status: 'active'  ")
            doc.write_text(quoted, encoding="utf-8")
            self.assertEqual(search(build_discovery(root), "pol-note")[0]["id"], "pol-note")
            for key, old, new in (("id", "pol-note", "pol-other"), ("kind", "policy", "reference"),
                                  ("status", "active", "superseded"), ("id", "pol-note", '"pol-other"'),
                                  ("kind", "policy", "'reference'"), ("status", "active", "active'")):
                with self.subTest(key=key):
                    doc.write_text(prose.replace(f"{key}: {old}", f"{key}: {new}", 1), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, f"metadata mismatch: pol-note:{key}"):
                        compile_handbook(root, registry / "compiled")

    def test_decision_status_matches_its_markdown_before_discovery(self):
        from automation.engineering_context.discovery import build_discovery, check_integrity, search
        from automation.engineering_context.handbook_compile import compile_handbook
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            decision = root / "decisions/legacy.md"
            decision.parent.mkdir()
            catalog = root / "machine-readable/catalog.yaml"
            catalog.parent.mkdir()
            (catalog.parent / "sources.yaml").write_text("sources:\n", encoding="utf-8")
            row = (
                "documents:\n  - id: adr-legacy\n    kind: decision\n"
                "    path: decisions/legacy.md\n    status: superseded\n    applies_to: [handbook]\n"
            )
            catalog.write_text(row, encoding="utf-8")
            decision.write_text("---\nstatus: superseded\n---\n# Legacy routing policy\n", encoding="utf-8")
            output = catalog.parent / "compiled"
            compile_handbook(root, output)
            index = build_discovery(root)
            self.assertEqual(search(index, "legacy routing"), [])
            self.assertEqual(search(index, "legacy routing", historical=True)[0]["status"], "superseded")

            catalog.write_text(row.replace("status: superseded", "status: accepted"), encoding="utf-8")
            message = "metadata mismatch: adr-legacy:status"
            self.assertIn(message, check_integrity(root))
            with self.assertRaisesRegex(ValueError, message):
                compile_handbook(root, output)

            catalog.write_text(row.replace("kind: decision", "kind: template"), encoding="utf-8")
            self.assertIn("metadata mismatch: adr-legacy:kind", check_integrity(root))
            with self.assertRaisesRegex(ValueError, "metadata mismatch: adr-legacy:kind"):
                build_discovery(root)

            catalog.write_text(row, encoding="utf-8")
            for metadata, key in (("id: wrong\nstatus: superseded", "id"),
                                  ("kind: standard\nstatus: superseded", "kind"),
                                  ("date: 2026-11-21", "status")):
                with self.subTest(metadata=metadata):
                    decision.write_text(f"---\n{metadata}\n---\n# Legacy routing policy\n", encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, f"metadata mismatch: adr-legacy:{key}"):
                        build_discovery(root)

    def test_discovery_requires_a_complete_frontmatter_closing_line(self):
        from automation.engineering_context.discovery import document_metadata

        for newline in ("\n", "\r\n"):
            header = "---" + newline + "id: fixture" + newline
            for closing in ("---", "--- \t"):
                with self.subTest(newline=newline, closing=closing):
                    self.assertEqual(document_metadata(header + closing)["id"].strip(), "fixture")
                    self.assertEqual(document_metadata(header + closing + newline + "# Visible")["id"].strip(), "fixture")
            for invalid in ("----", "--- continuation"):
                with self.subTest(newline=newline, invalid=invalid):
                    self.assertEqual(document_metadata(header + invalid + newline + "# Visible"), {})

    def test_discovery_title_excludes_recognized_leading_metadata(self):
        from automation.engineering_context.discovery import build_discovery, knowledge_tree, search

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "machine-readable"
            registry.mkdir()
            (registry / "catalog.yaml").write_text(
                "documents:\n  - id: metadata-title\n    kind: entrypoint\n"
                "    path: sample.md\n    status: active\n    applies_to: [all]\n", encoding="utf-8",
            )
            preamble = "---\n# Editor note ###\nowner: sample\n"
            for text, expected in (
                (preamble + "---\nIntro paragraph.\n\n# Reader heading ###\n", "Reader heading"),
                (preamble + "---", "metadata title"),
                (preamble + "----\n# Raw heading\n", "Editor note"),
                (preamble + "---\n~~~\n# Example\n~~~\n   # Actual title\n", "Actual title"),
            ):
                with self.subTest(text=text):
                    (root / "sample.md").write_text(text, encoding="utf-8")
                    index = build_discovery(root)
                    self.assertEqual(search(index, "metadata-title", limit=1)[0]["title"], expected)
                    self.assertEqual(knowledge_tree(index)["children"][0]["children"][0]["title"], expected)

    def test_discovery_views_use_the_governed_frontmatter_boundary(self):
        from automation.engineering_context.discovery import _markdown_text_views, document_metadata

        header = (
            "---\n"
            "id: reference-fixture\n"
            "owner: documentation---editors\n"
            'editorial_note: "[Metadata only](internal-note.md)"\n'
            "---\n"
        )
        body = "\n# Visible editorial guide\n\n---\n\n[Follow-up](review.md#heading).\n"
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                text = (header + body).replace("\n", newline)
                metadata = document_metadata(text, artifact_id="reference-fixture")
                self.assertEqual(metadata["owner"].strip(), "documentation---editors")
                prose, links = _markdown_text_views(text)
                expected = ("\n" + body).replace("\n", newline)
                self.assertEqual(prose, expected)
                self.assertEqual(links, expected)
        # A BOM is not a new metadata syntax. Ordinary body horizontal rules survive.
        self.assertEqual(_markdown_text_views("\ufeff" + body), ("\ufeff" + body,) * 2)
        self.assertEqual(_markdown_text_views(body), (body,) * 2)

    def test_list_fence_keeps_later_navigation_without_reviving_earlier_standalone_examples(self):
        from automation.engineering_context.discovery import build_discovery

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "references").mkdir()
            (root / "machine-readable").mkdir()
            names = ("owner", "visible", "sample", "metadata")
            catalog = ["documents:"]
            for name in names:
                path = f"references/{name}.md"
                catalog.extend((f"  - id: ref-{name}", "    kind: reference", f"    path: {path}",
                                "    status: active", "    applies_to: [fixture]"))
                (root / path).write_text(f"# {name}\n", encoding="utf-8")
            (root / "machine-readable/catalog.yaml").write_text("\n".join(catalog), encoding="utf-8")
            owner = root / "references/owner.md"
            header = "---\nid: ref-owner\nnote: '[Metadata](metadata.md)'\n---\n"
            example = "```text\n[Earlier example](sample.md)\n```\n"
            separate_section = "- Ordinary item.\n\n## New section\n\n  ~~~text\n  [Example](sample.md)\n  ~~~\n"
            for list_example in ("- ```text\n  sample\n  ```\n", "1. Notes\n\n   ~~~text\n   sample\n", separate_section):
                with self.subTest(list_example=list_example):
                    owner.write_text(header + example + list_example + "\n[Visible](visible.md)\n", encoding="utf-8")
                    index = build_discovery(root)
                    related = {edge["to"] for edge in index["edges"] if edge["from"] == "ref-owner" and edge["type"] == "related"}
                    self.assertEqual(related, {"ref-visible"})

    def test_routing_decision_discovery_links_partial_and_complete_replacements(self):
        from automation.engineering_context.discovery import build_discovery, search
        index = build_discovery(ROOT)
        fixed_roles = "adr-0004-owner-authorized-compact-role-pods"
        upstream_catalog = "adr-0005-agency-agents-upstream-specialists"
        dynamic_routing = "adr-0006-dynamic-agency-agent-runtime-routing"
        quality_routing = "adr-0011-quality-first-codex-subagent-routing"
        manual_updates = "adr-0012-handbook-discovery-and-safe-preflight-update"
        for decision, amendment in ((upstream_catalog, dynamic_routing),
                                    (dynamic_routing, quality_routing),
                                    (quality_routing, manual_updates)):
            with self.subTest(decision=decision):
                entry = next(item for item in search(index, decision, limit=100) if item["id"] == decision)
                self.assertEqual(entry["status"], "accepted")
                self.assertIn(amendment, entry["amended_by"])
                self.assertNotIn({"from": amendment, "to": decision, "type": "supersedes"}, index["edges"])
        self.assertIn({"from": dynamic_routing, "to": fixed_roles, "type": "supersedes"}, index["edges"])
        self.assertNotIn(fixed_roles, {item["id"] for item in search(index, fixed_roles, limit=100)})
        archived = search(index, fixed_roles, limit=100, historical=True)
        self.assertIn(fixed_roles, {item["id"] for item in archived})

    def test_discovery_emits_related_links_from_prose_outside_supported_fences(self):
        from automation.engineering_context.discovery import build_discovery

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "standards").mkdir()
            (root / "references").mkdir()
            (root / "machine-readable").mkdir()
            owner, linked, alias, sample = "std-links", "ref-linked", "ref-alias", "ref-example"
            docs = ((owner, "standard", "standards/links.md"), (linked, "reference", "references/linked.md"),
                    (alias, "reference", "references/alias.md"), (sample, "reference", "references/example.md"))
            catalog = ["documents:\n"]
            for uid, kind, path in docs:
                catalog.append(
                    f"  - id: {uid}\n    kind: {kind}\n    path: {path}\n    status: active\n    applies_to: [all]\n"
                )
                (root / path).write_text(f"---\nid: {uid}\nkind: {kind}\nstatus: active\n---\n# Fixture\n", encoding="utf-8")
            (root / "machine-readable/catalog.yaml").write_text("".join(catalog), encoding="utf-8")
            path = root / "standards/links.md"
            path.write_text(path.read_text(encoding="utf-8") + (
                "\n[Real link](../references/linked.md#section)\n"
                "\n```text\n[Example](../references/example.md)\n```\n"
                "\n~~~markdown\n[Example](../references/example.md)\n~~~\n"
                "\n````markdown\n```text\nshort fence\n```\n"
                "[Still fenced](../references/example.md)\n````\n"
                "\n[Alias](../references/./alias.md#section)\n"
            ), encoding="utf-8")
            index = build_discovery(root, {
                "fixture-child": {"source": owner, "requires": ["fixture-parent"]},
                "fixture-parent": {"source": owner},
            })
            self.assertEqual({edge["to"] for edge in index["edges"] if edge["from"] == owner and
                              edge["type"] == "related"}, {linked, alias})
            self.assertIn({"from": "unit:fixture-child", "to": "unit:fixture-parent", "type": "requires"}, index["edges"])
            excerpt = next(doc["excerpt"] for doc in index["documents"] if doc["id"] == owner)
            self.assertNotIn("example.md", excerpt)

    def test_invalid_typed_graph_dependencies_and_cycles(self):
        from automation.engineering_context.discovery import validate_edges
        nodes = {"a", "b"}
        for edges in (
            [{"from": "a", "to": "missing", "type": "requires"}],
            [{"from": "a", "to": "b", "type": "requires"}, {"from": "b", "to": "a", "type": "requires"}],
            [{"from": "a", "to": "b", "type": "unknown"}],
        ):
            with self.assertRaises(ValueError):
                validate_edges(nodes, edges)

    def test_supersession_graph_accepts_deep_lineage_and_identifies_a_cycle(self):
        from automation.engineering_context.discovery import validate_edges

        lineage = [f"ref-version-{i:04d}" for i in range(1150)]
        edges = [
            {"from": current, "to": previous, "type": "supersedes"}
            for current, previous in zip(lineage, lineage[1:])
        ]
        validate_edges(set(lineage), edges)
        edges.append({"from": lineage[-1], "to": lineage[0], "type": "supersedes"})
        with self.assertRaisesRegex(ValueError, "cyclic supersedes dependency: ref-version-0000"):
            validate_edges(set(lineage), edges)


    def test_manual_handbook_adoption_review_routes_existing_evidence_only(self):
        from automation.engineering_context.cli import _load_compiled
        from automation.engineering_context.context_solver import solve_context

        view = _load_compiled(ROOT / "machine-readable/compiled", "verification")
        unit_id = "manual-handbook-adoption-evidence"
        for task in (
            "Audit the existing manual Engineering Handbook skill installation on Windows.",
            "Verifica que el manifiesto del bundle instalado del Engineering Handbook coincide con el checkout de confianza.",
            "No actives hooks ni descargues nada; revisa la instalación manual ya existente del Engineering Handbook.",
            "Verify the installed Engineering Handbook bundle using README as a reference.",
        ):
            with self.subTest(task=task):
                descriptor = describe_task(task, EMPTY)
                self.assertEqual(descriptor.intent, ("review",))
                self.assertFalse(descriptor.operations)
                capsule = solve_context(view, descriptor, "verification")
                self.assertIn(unit_id, capsule.required_evidence)
                self.assertIn("pb-handbook-discovery-and-update", capsule.provenance)
        for task in (
            "Install the Engineering Handbook skill manually on Windows.",
            "Actualiza el Engineering Handbook instalado en Windows.",
            "Review the installed Engineering Handbook bundle manifest documentation.",
            "Revisa la documentación de la instalación manual existente del Engineering Handbook.",
            "Audit the employee handbook and onboarding documentation.",
            "Audit the label next to the installed Engineering Handbook bundle.",
            "Audit the existing installation of our reporting utility alongside the Engineering Handbook docs.",
            "Do not audit the existing Engineering Handbook installation; review support logs.",
        ):
            with self.subTest(task=task):
                descriptor = describe_task(task, EMPTY)
                self.assertNotIn("handbook-manual-adoption-review", descriptor.archetypes)
                self.assertNotIn(unit_id, solve_context(view, descriptor, "verification").required_evidence)

    def test_adaptive_budget_never_claims_unmatched_task_is_safe(self):
        from automation.engineering_context.context_solver import budget_for, assessment_status
        simple = describe_task("Correct a typo", EMPTY)
        risky = describe_task("Migra datos y cambia permisos y secretos en producción", EMPTY)
        self.assertGreater(budget_for(risky).hard_max, budget_for(simple).hard_max)
        self.assertEqual(assessment_status(simple), "needs-discovery")


if __name__ == "__main__":
    unittest.main()
