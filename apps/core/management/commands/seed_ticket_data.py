from datetime import datetime

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import DatabaseError, connection, transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.categories.models import Category
from apps.core.management.commands.seed_initial_data import InitialDataSeeder
from config.environment import Environment


class TicketDataSeeder:
    """Deja las cuentas y los tickets de la práctica como al inicio."""

    ACCOUNTS = (
        ("usuario1", "Andrea", "Vera", Role.USER),
        ("usuario2", "Luis", "Mora", Role.USER),
        ("tecnico1", "Carla", "Ríos", Role.TECHNICIAN),
        ("tecnico2", "Diego", "Paz", Role.TECHNICIAN),
    )
    EMAIL_DOMAIN = "soporteti.test"

    STATUSES = ("open", "in_progress", "resolved", "closed")
    TICKET_FIELDS = (
        "title",
        "description",
        "category",
        "status",
        "requester",
        "assigned_to",
        "resolved_at",
        "closed_at",
    )
    COMMENT_FIELDS = ("ticket", "author", "body")

    TICKETS = (
        {
            "title": "No enciende la computadora",
            "description": "Presiono el botón de encendido y no hay luces ni sonido.",
            "category": "Equipos",
            "status": "open",
            "requester": "usuario1",
            "created_at": "2026-11-16 08:15",
        },
        {
            "title": "La impresora atasca el papel",
            "description": "Se atasca al imprimir más de dos hojas seguidas.",
            "category": "Impresoras",
            "status": "open",
            "requester": "usuario2",
            "created_at": "2026-11-16 09:40",
            "comments": (("usuario2", "También ocurre con papel nuevo.", "2026-11-16 10:05"),),
        },
        {
            "title": "Sin conexión a la red inalámbrica",
            "description": "El portátil no encuentra la red de la oficina.",
            "category": "Redes e internet",
            "status": "open",
            "requester": "usuario1",
            "assigned_to": "tecnico1",
            "created_at": "2026-11-13 11:20",
        },
        {
            "title": "El programa de facturación se cierra solo",
            "description": "Se cierra al guardar una factura y no muestra ningún mensaje.",
            "category": "Software",
            "status": "in_progress",
            "requester": "usuario2",
            "assigned_to": "tecnico1",
            "created_at": "2026-11-12 14:30",
            "comments": (
                ("tecnico1", "¿Ocurre con todas las facturas o solo con algunas?", "2026-11-12 15:10"),
                ("usuario2", "Solo con las que tienen más de diez productos.", "2026-11-12 15:45"),
            ),
        },
        {
            "title": "No llegan los correos externos",
            "description": "Recibo los correos internos, pero no los de proveedores.",
            "category": "Correo electrónico",
            "status": "in_progress",
            "requester": "usuario1",
            "assigned_to": "tecnico2",
            "created_at": "2026-11-12 08:50",
            "comments": (("tecnico2", "Estoy revisando el filtro de correo no deseado.", "2026-11-12 10:00"),),
        },
        {
            "title": "Cuenta bloqueada por intentos fallidos",
            "description": "Escribí mal la contraseña varias veces y ya no puedo entrar.",
            "category": "Accesos y cuentas",
            "status": "resolved",
            "requester": "usuario2",
            "assigned_to": "tecnico2",
            "created_at": "2026-11-11 09:00",
            "resolved_at": "2026-11-11 11:30",
            "comments": (("tecnico2", "Desbloqueé la cuenta. Intenta entrar de nuevo.", "2026-11-11 11:30"),),
        },
        {
            "title": "Cambio de teclado dañado",
            "description": "Varias teclas no responden.",
            "category": "Equipos",
            "status": "closed",
            "requester": "usuario1",
            "assigned_to": "tecnico1",
            "created_at": "2026-11-09 10:10",
            "resolved_at": "2026-11-09 15:40",
            "closed_at": "2026-11-10 08:30",
            "comments": (
                ("tecnico1", "Reemplacé el teclado.", "2026-11-09 15:40"),
                ("usuario1", "Funciona bien, gracias.", "2026-11-09 16:05"),
            ),
        },
        {
            "title": "Instalación del lector de PDF",
            "description": "Necesito abrir y firmar documentos PDF.",
            "category": "Software",
            "status": "closed",
            "requester": "usuario2",
            "assigned_to": "tecnico2",
            "created_at": "2026-11-05 13:00",
            "resolved_at": "2026-11-06 09:20",
            "closed_at": "2026-11-06 12:00",
        },
    )

    def __init__(self, environment, output, warn):
        self.env = environment
        self.output = output
        self.warn = warn
        self.base = InitialDataSeeder(environment, output)

    def run(self):
        """Carga las cuentas y, si los modelos están listos, los tickets."""
        with transaction.atomic():
            accounts = self.seed_accounts()
        self.output(f"Cuentas listas: {', '.join(user.email for user in accounts.values())}.")

        ticket_model, comment_model = self.find_models()
        problem = self.find_problem(ticket_model, comment_model)
        if problem:
            self.warn(f"No se cargaron los tickets: {problem}")
            return
        try:
            with transaction.atomic():
                comments = self.seed_tickets(ticket_model, comment_model, accounts)
        except (DatabaseError, TypeError, ValueError) as error:
            raise CommandError(
                "Las cuentas están listas, pero no se pudieron cargar los tickets. "
                f"Revisa los campos de Ticket y Comment. Detalle: {error}"
            )
        self.output(f"Tickets listos: {len(self.TICKETS)}, con {comments} comentarios.")

    def seed_accounts(self):
        """Crea las cuentas de la práctica o restablece las que ya existen."""
        password = self.env.get_str("DEMO_USERS_PASSWORD")
        if not password:
            raise CommandError("Falta DEMO_USERS_PASSWORD en .env.")
        self.base.ensure_strong_password(password, "DEMO_USERS_PASSWORD")
        return {account[0]: self.seed_account(password, *account) for account in self.ACCOUNTS}

    def seed_account(self, password, username, first_name, last_name, role):
        """Deja una cuenta con sus datos, contraseña y rol iniciales."""
        email = f"{username}@{self.EMAIL_DOMAIN}"
        matches = list(User.objects.filter(Q(email=email) | Q(username=username)))
        if len(matches) > 1 or any(user.is_superuser for user in matches):
            raise CommandError(f"Otra cuenta ya usa el nombre {username} o el correo {email}. Cámbialos y repite.")
        user = matches[0] if matches else User()
        user.username, user.email = username, email
        user.first_name, user.last_name = first_name, last_name
        user.is_active = True
        if not user.check_password(password):
            user.set_password(password)
        user.save()
        user.assign_role(role)
        return user

    def find_models(self):
        """Devuelve los modelos Ticket y Comment, o None por cada uno que aún no exista."""
        models = []
        for name in ("Ticket", "Comment"):
            try:
                models.append(apps.get_model("tickets", name))
            except LookupError:
                models.append(None)
        return models

    def find_problem(self, ticket_model, comment_model):
        """Explica qué falta en los modelos para cargar los tickets, o devuelve None."""
        for name, model, fields in (
            ("Ticket", ticket_model, self.TICKET_FIELDS),
            ("Comment", comment_model, self.COMMENT_FIELDS),
        ):
            if model is None:
                return f"todavía no existe el modelo {name} en la app tickets."
            existing = {field.name for field in model._meta.get_fields()}
            missing = [field for field in fields if field not in existing]
            if missing:
                return f"al modelo {name} le faltan estos campos: {', '.join(missing)}."
            if not self.is_migrated(model):
                return f"faltan migraciones del modelo {name}. Ejecuta makemigrations y migrate."
        choices = dict(ticket_model._meta.get_field("status").flatchoices)
        missing = [status for status in self.STATUSES if status not in choices]
        if choices and missing:
            return f"al campo status le faltan estos códigos: {', '.join(missing)}."
        return None

    def is_migrated(self, model):
        """Indica si la tabla del modelo existe y tiene todas sus columnas."""
        table = model._meta.db_table
        with connection.cursor() as cursor:
            if table not in connection.introspection.table_names(cursor):
                return False
            columns = {column.name for column in connection.introspection.get_table_description(cursor, table)}
        return all(field.column in columns for field in model._meta.local_concrete_fields)

    def seed_tickets(self, ticket_model, comment_model, accounts):
        """Reemplaza todos los tickets y comentarios por los iniciales, siempre con los mismos id."""
        comment_model._base_manager.all().delete()
        ticket_model._base_manager.all().delete()
        self.base.seed_categories(None)

        comments = 0
        for number, data in enumerate(self.TICKETS, start=1):
            ticket = ticket_model(
                pk=number,
                title=data["title"],
                description=data["description"],
                category=Category.objects.get(name__iexact=data["category"]),
                status=data["status"],
                requester=accounts[data["requester"]],
                assigned_to=accounts.get(data.get("assigned_to")),
                resolved_at=self.parse_date(data.get("resolved_at")),
                closed_at=self.parse_date(data.get("closed_at")),
            )
            last_change = data.get("closed_at") or data.get("resolved_at") or data["created_at"]
            self.insert(ticket, data["created_at"], last_change)
            for author, body, date in data.get("comments", ()):
                comments += 1
                self.insert(comment_model(pk=comments, ticket=ticket, author=accounts[author], body=body), date, date)
        self.reset_sequences(ticket_model, comment_model)
        return comments

    def insert(self, record, created_at, updated_at):
        """Guarda el registro sin pasar por save() y le pone sus fechas, si el modelo las tiene."""
        manager = type(record)._base_manager
        manager.bulk_create([record])
        existing = {field.name for field in record._meta.concrete_fields}
        dates = {"created_at": self.parse_date(created_at), "updated_at": self.parse_date(updated_at)}
        dates = {name: value for name, value in dates.items() if name in existing}
        if dates:
            manager.filter(pk=record.pk).update(**dates)

    def reset_sequences(self, *models):
        """Hace que los próximos registros continúen la numeración."""
        with connection.cursor() as cursor:
            for statement in connection.ops.sequence_reset_sql(no_style(), models):
                cursor.execute(statement)

    def parse_date(self, value):
        """Convierte el texto en una fecha con la zona horaria del proyecto."""
        return timezone.make_aware(datetime.fromisoformat(value)) if value else None


class Command(BaseCommand):
    """Carga las cuentas y los tickets de la práctica."""

    help = "Deja las cuentas y los tickets de la práctica como al inicio. Reemplaza todos los tickets."

    def handle(self, *args, **options):
        def warn(message):
            self.stdout.write(self.style.WARNING(message))

        TicketDataSeeder(Environment(), self.stdout.write, warn).run()
