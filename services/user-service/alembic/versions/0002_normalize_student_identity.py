"""Normaliza CPF e email dos perfis existentes sem mesclar cadastros."""
from alembic import op
import sqlalchemy as sa
import re

revision = "0002_identity"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, cpf, email FROM students ORDER BY id")).mappings().all()
    cpfs, emails, updates = set(), set(), []
    for row in rows:
        raw = row["cpf"].strip()
        if not re.fullmatch(r"(?:[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2})", raw):
            raise RuntimeError(f"CPF legado invalido no perfil {row['id']}; corrija antes da migracao.")
        cpf = re.sub(r"[.-]", "", raw)
        email = row["email"].strip().lower()
        if cpf in cpfs or email in emails:
            raise RuntimeError(f"Identidade duplicada no perfil {row['id']}; revise os cadastros antes da migracao.")
        cpfs.add(cpf)
        emails.add(email)
        updates.append({"id": row["id"], "cpf": cpf, "email": email})
    for row in updates:
        conn.execute(sa.text("UPDATE students SET cpf=:cpf, email=:email WHERE id=:id"), row)


def downgrade():
    # A formatacao original nao pode ser recuperada.
    pass
