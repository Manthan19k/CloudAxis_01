import test, { describe, it } from "node:test";
import assert from "node:assert/strict";

import {
  normalizeRole,
  hasPermission,
  isAdmin,
  canProvision,
  canAckAlerts,
  canManageUsers,
  canManageInventory,
  ROLE_PERMISSIONS,
} from "../src/lib/permissions-core.ts";

describe("Frontend Permissions & RBAC Suite", () => {
  describe("Role Normalization", () => {
    it("normalizes uppercase and mixed-case roles", () => {
      assert.equal(normalizeRole("ADMIN"), "admin");
      assert.equal(normalizeRole("Engineer"), "engineer");
      assert.equal(normalizeRole("  Manager  "), "manager");
      assert.equal(normalizeRole("viewer"), "viewer");
    });

    it("falls back to viewer for null, undefined, or empty values", () => {
      assert.equal(normalizeRole(null), "viewer");
      assert.equal(normalizeRole(undefined), "viewer");
      assert.equal(normalizeRole(""), "viewer");
    });
  });

  describe("Admin Role Permissions", () => {
    const admin = "admin";

    it("identifies as admin", () => {
      assert.equal(isAdmin(admin), true);
      assert.equal(isAdmin("ADMIN"), true);
    });

    it("has full permissions across all operations", () => {
      assert.equal(canManageUsers(admin), true);
      assert.equal(canProvision(admin), true);
      assert.equal(canAckAlerts(admin), true);
      assert.equal(canManageInventory(admin), true);
      assert.equal(hasPermission(admin, "manage_roles"), true);
      assert.equal(hasPermission(admin, "manage_settings"), true);
      assert.equal(hasPermission(admin, "create_alerts"), true);
      assert.equal(hasPermission(admin, "ingest_monitoring"), true);
      assert.equal(hasPermission(admin, "view_admin"), true);
      assert.equal(hasPermission(admin, "view_infrastructure"), true);
      assert.equal(hasPermission(admin, "view_operations"), true);
    });
  });

  describe("Engineer Role Permissions", () => {
    const engineer = "engineer";

    it("is not admin", () => {
      assert.equal(isAdmin(engineer), false);
    });

    it("can provision infrastructure and manage inventory", () => {
      assert.equal(canProvision(engineer), true);
      assert.equal(canManageInventory(engineer), true);
      assert.equal(canAckAlerts(engineer), true);
      assert.equal(hasPermission(engineer, "create_alerts"), true);
      assert.equal(hasPermission(engineer, "ingest_monitoring"), true);
    });

    it("cannot manage users, roles, or settings", () => {
      assert.equal(canManageUsers(engineer), false);
      assert.equal(hasPermission(engineer, "manage_roles"), false);
      assert.equal(hasPermission(engineer, "manage_settings"), false);
      assert.equal(hasPermission(engineer, "view_admin"), false);
    });
  });

  describe("Manager Role Permissions", () => {
    const manager = "manager";

    it("can acknowledge alerts and view operations", () => {
      assert.equal(canAckAlerts(manager), true);
      assert.equal(hasPermission(manager, "view_infrastructure"), true);
      assert.equal(hasPermission(manager, "view_operations"), true);
    });

    it("cannot provision infrastructure or manage users", () => {
      assert.equal(canProvision(manager), false);
      assert.equal(canManageInventory(manager), false);
      assert.equal(canManageUsers(manager), false);
      assert.equal(hasPermission(manager, "manage_roles"), false);
      assert.equal(hasPermission(manager, "manage_settings"), false);
    });
  });

  describe("Viewer Role Permissions", () => {
    const viewer = "viewer";

    it("has read-only view access", () => {
      assert.equal(hasPermission(viewer, "view_infrastructure"), true);
      assert.equal(hasPermission(viewer, "view_operations"), true);
    });

    it("is forbidden from all mutations", () => {
      assert.equal(canProvision(viewer), false);
      assert.equal(canAckAlerts(viewer), false);
      assert.equal(canManageInventory(viewer), false);
      assert.equal(canManageUsers(viewer), false);
      assert.equal(hasPermission(viewer, "create_alerts"), false);
      assert.equal(hasPermission(viewer, "manage_settings"), false);
    });
  });

  describe("Unknown / Untrusted Role Fallback", () => {
    it("falls back safely to viewer privileges for unrecognized roles", () => {
      const suspiciousRoles = ["guest", "intruder", "operator", "root", "unknown"];
      for (const role of suspiciousRoles) {
        assert.equal(hasPermission(role, "view_infrastructure"), true);
        assert.equal(canProvision(role), false);
        assert.equal(canManageUsers(role), false);
        assert.equal(canAckAlerts(role), false);
        assert.equal(isAdmin(role), false);
      }
    });
  });
});

