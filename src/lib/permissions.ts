import { useAuth } from "@/lib/auth";
import {
  type PermissionAction,
  type RoleType,
  ROLE_PERMISSIONS,
  normalizeRole,
  hasPermission,
  isAdmin,
  canProvision,
  canAckAlerts,
  canManageUsers,
  canManageInventory,
} from "./permissions-core";

export {
  type PermissionAction,
  type RoleType,
  ROLE_PERMISSIONS,
  normalizeRole,
  hasPermission,
  isAdmin,
  canProvision,
  canAckAlerts,
  canManageUsers,
  canManageInventory,
};

export function usePermissions() {
  const { user } = useAuth();
  const role = normalizeRole(user?.role);

  return {
    role,
    isAdmin: role === "admin",
    isEngineer: role === "engineer",
    isManager: role === "manager",
    isViewer: role === "viewer",
    canManageUsers: hasPermission(role, "manage_users"),
    canManageRoles: hasPermission(role, "manage_roles"),
    canManageSettings: hasPermission(role, "manage_settings"),
    canProvision: hasPermission(role, "provision_infrastructure"),
    canAckAlerts: hasPermission(role, "ack_alerts"),
    canManageInventory: hasPermission(role, "manage_inventory"),
    hasPermission: (action: PermissionAction) => hasPermission(role, action),
  };
}
