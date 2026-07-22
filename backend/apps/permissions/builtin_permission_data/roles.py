"""内置角色数据。"""

ROLE_SUPER_ADMIN = "super_admin"
ROLE_ADMIN = "admin"
ROLE_MEMBER = "member"
BUILTIN_ROLES = [
    {
        "code": ROLE_SUPER_ADMIN,
        "description": "拥有系统全部权限的内置角色",
        "name": "超管",
        "sort_order": 10,
    },
    {
        "code": ROLE_ADMIN,
        "description": "拥有业务管理权限，不包含权限系统配置",
        "name": "管理员",
        "sort_order": 20,
    },
    {
        "code": ROLE_MEMBER,
        "description": "普通成员，默认不授予系统管理权限",
        "name": "成员",
        "sort_order": 30,
    },
]
