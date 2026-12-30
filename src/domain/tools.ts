import type { ToolName } from '@/types/domain'

export const TOOL_LABEL: Record<ToolName, string> = {
  get_my_orders: '查询本人订单',
  get_order_detail: '核对订单详情',
  get_logistics: '查询物流轨迹',
  search_policy: '检索售后政策',
  check_after_sales_eligibility: '预判售后资格',
  create_after_sales_ticket: '创建售后工单',
  get_ticket_status: '查询工单状态',
  handoff_to_human: '转接人工客服',
  llm_generate: '生成回复',
}

export const TOOL_RISK: Record<ToolName, '低' | '中'> = {
  get_my_orders: '低',
  get_order_detail: '低',
  get_logistics: '低',
  search_policy: '低',
  check_after_sales_eligibility: '中',
  create_after_sales_ticket: '中',
  get_ticket_status: '低',
  handoff_to_human: '中',
  llm_generate: '低',
}

export const TOOL_DESCRIPTION: Record<ToolName, string> = {
  get_my_orders: '读取当前登录用户自己的订单摘要；用户 ID 由后端会话注入。',
  get_order_detail: '按订单 ID 读取详情，查询前强制校验订单归属。',
  get_logistics: '按订单读取物流轨迹，不返回未经确认的预计送达时间。',
  search_policy: '检索已生效的店铺政策片段，返回来源、版本与相关度分数。',
  check_after_sales_eligibility: '按确定性规则预判售后资格，不调用大模型。',
  create_after_sales_ticket: '写入售后工单；相同幂等键不会重复创建。',
  get_ticket_status: '查询本人工单状态与处理记录。',
  handoff_to_human: '创建或升级人工工单，并附带摘要、工具轨迹与政策依据。',
  llm_generate: '由大模型在事实包约束下改写回复，经校验后才展示；失败时回退规则模板。',
}
