/**
 * backend 模型 → 前端 TypeScript 类型映射。
 * 与 backend/apps/<app>/serializers.py 一一对照，保持手工同步。
 *
 * 兼容入口：业务类型已按模块拆到 api/types/ 下；旧的 #/api/types
 * 引用继续通过本文件统一导出，避免调用方批量改路径。
 */
export * from './types/index';
