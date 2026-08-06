// 跨端共享协议 - TypeScript 镜像（与 shared/python/ai_platform_protocol.py 同源）
// M0 阶段手动同步；后续可由 Python 端 pydantic → openapi-typescript 自动生成。

export type ComplianceLevel = "green" | "yellow" | "red";
export type RouteMode = "byok" | "relay";
export type TaskStatus = "pending" | "running" | "success" | "failed" | "canceled";
export type WatermarkLevel = "standard" | "light" | "clean";

export interface NodeInfo {
  node_id: string;
  title: string;
  compliance: ComplianceLevel;
  supports_byok: boolean;
  supports_relay: boolean;
  requires_token: boolean;
  description: string;
}

export interface SubmitParams {
  node_id: string;
  params: Record<string, unknown>;
  route_mode: RouteMode;
  watermark_level?: WatermarkLevel;
  byok_key_ref?: string;          // 仅引用，不传原值
  compliance_token?: string;      // 🔴 能力必填
  priority?: number;
  timeout_seconds?: number;
}

export interface Task {
  id: string;
  node_id: string;
  params: Record<string, unknown>;
  route_mode: RouteMode;
  watermark_level: WatermarkLevel;
  status: TaskStatus;
  progress: number;
  result?: Record<string, unknown> | null;
  error?: string | null;
  compliance_token?: string | null;
  created_at: string;
  updated_at: string;
}

export interface FeatureFlag {
  node_id: string;
  enabled: boolean;
  reason: string;
  version_constraint: string;
  region_constraint: string[];
}

export interface AuditRecord {
  task_id: string;
  node_id: string;
  compliance_level: ComplianceLevel;
  route_mode: RouteMode;
  watermark_level: WatermarkLevel;
  asset_hashes: string[];
  auth_record_id?: string | null;
  operator: string;
  occurred_at: string;
}

export const COMPLIANCE_META: Record<ComplianceLevel, { label: string; color: string; tooltip: string }> = {
  green:  { label: "标准",  color: "#67c23a", tooltip: "无权属争议：仅审计" },
  yellow: { label: "提示",  color: "#e6a23c", tooltip: "可能被滥用：用途声明+审计" },
  red:    { label: "敏感",  color: "#f56c6c", tooltip: "人脸/换装：强制令牌+永久显式水印" },
};