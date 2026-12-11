from fastapi import APIRouter
from app.endpoints import (
    auth,
    key_movement,
    key,
    common,
    user,
    permission,
    screen,
    # audit_log,
)

api_router = APIRouter()

# Autenticação / Sessão SSO
api_router.include_router(
    auth.router,
    prefix="/auth",
    tags=["Authentication"],
)

# Movimentações de Retirada e Devolução (tb_key_movements)
api_router.include_router(
    key_movement.router,
    prefix="/key-movements",
    tags=["Key Movements"],
)

# Chaves / Claviculário (tb_keys)
api_router.include_router(
    key.router,
    prefix="/keys",
    tags=["Keys"],
)

# Recursos Auxiliares (Blocks, Departments, Floors, Statuses, Keys Lookups)
api_router.include_router(
    common.router,
    prefix="/common",
    tags=["Common Resources"],
)

# Colaboradores e Operadores (tb_users, tb_requesters, tb_system_users)
api_router.include_router(
    user.router,
    prefix="/users",
    tags=["Users"],
)

# Permissões e Perfis de Acesso (tb_roles, tb_permissions, tb_role_permissions, tb_system_user_roles, tb_system_user_permissions)
api_router.include_router(
    permission.router,
    prefix="/permissions",
    tags=["Permissions"],
)

# Telas e Menus de Navegação (tb_screens, tb_role_screens, tb_system_user_screens)
api_router.include_router(
    screen.router,
    prefix="/screens",
    tags=["Screens"],
)

# # Logs de Auditoria (tb_audit_logs)
# api_router.include_router(
#     audit_log.router,
#     prefix="/audit-logs",
#     tags=["Audit Logs"],
# )