<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { CircleAlert, CircleCheck } from '@lucide/vue'
import EmptyState from '@/components/EmptyState.vue'
import { useCatalogStore } from '@/stores/catalog'
import { useUiStore } from '@/stores/ui'
import type { PolicyRule } from '@/types/domain'
import { dateTimeOf, formatInteger } from '@/domain/format'

const route = useRoute()
const router = useRouter()
const catalog = useCatalogStore()
const ui = useUiStore()

const selectedId = ref('')

const enabledCount = computed(() => catalog.rules.filter((rule) => rule.enabled).length)
const disabledCount = computed(() => catalog.rules.length - enabledCount.value)
const eligibilityTool = computed(() =>
  catalog.metrics[14]?.tools.find((row) => row.tool === 'check_after_sales_eligibility'),
)

onMounted(() => {
  void catalog.ensureMetrics(14).catch(() => {
    /* the rule list itself does not depend on metrics */
  })
})

const selectedRule = computed<PolicyRule | null>(
  () => catalog.rules.find((rule) => rule.id === selectedId.value) ?? null,
)

const VERIFY_HINTS: Record<string, string> = {
  'R-UNSIGN-01': '在顾客端问「香薰礼盒能退吗？」，未签收订单会先要求确认签收；停用后会直接进入后续校验。',
  'R-TIME-01': '在顾客端问「耳机拆封了还能退吗？」，证据栏会显示订单签收后仍在 168 小时内。',
  'R-TIME-02': '在顾客端问「护颈枕能退吗？」，签收已超过 7 天，会返回「初步不符合」；停用后同一输入会变成初步符合。',
  'R-DIGI-02': '在顾客端问「耳机拆封了还能退吗？」，选择「未激活」，会返回「初步符合」并给出申请入口。',
  'R-DIGI-01': '在顾客端问「耳机拆封了还能退吗？」，选择「已激活」，会返回「初步不符合」；停用后同一选择会变成初步符合。',
  'R-DIGI-03': '在顾客端对数码商品选择「有质量问题」，会转人工核验；签收超过 7 天但不超过 15 天时仍可按性能故障核验。',
  'R-FRAG-01': '在顾客端对未拆封的香氛礼盒咨询退货，选择「已经拆封」会返回「初步不符合」。',
  'R-QUAL-01': '在顾客端输入「耳机有质量问题」，会创建高优先级工单并转人工，不承诺退款。',
  'R-LOGI-01': '在顾客端对已签收订单输入「显示签收但没收到」，会转人工调取签收底单，不直接认定丢件。',
  'R-REFUND-01': '在顾客端问「退款怎么还没到账？」，回复只说明「退款处理中」，不会声称已到账。',
  'R-PROMO-01': '活动补充规则仍在草稿阶段，默认停用；启用后会参与活动订单的赠品折抵预判。',
}

function selectRule(ruleId: string, updateQuery = true): void {
  selectedId.value = ruleId
  if (updateQuery && route.query.rule !== ruleId) {
    void router.replace({ path: '/admin/rules', query: { rule: ruleId } })
  }
}

function syncFromQuery(): void {
  const value = route.query.rule
  const wanted = typeof value === 'string' ? value : null
  if (wanted && catalog.rules.some((rule) => rule.id === wanted)) {
    selectedId.value = wanted
    return
  }
  if (!catalog.rules.some((rule) => rule.id === selectedId.value)) {
    selectedId.value = catalog.rules[0]?.id ?? ''
  }
}

watch(
  () => [route.query.rule, catalog.rules.length],
  () => syncFromQuery(),
  { immediate: true },
)

const toggling = ref('')

async function onToggle(rule: PolicyRule): Promise<void> {
  if (toggling.value) return
  toggling.value = rule.id
  try {
    const enabled = await catalog.toggleRule(rule.id)
    ui.notify(
      enabled
        ? `已启用 ${rule.code}，后续资格预判立即按新配置执行`
        : `已停用 ${rule.code}，后续资格预判将跳过这条规则`,
      enabled ? 'success' : 'info',
    )
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '规则切换失败，请重试', 'error')
  } finally {
    toggling.value = ''
  }
}
</script>

<template>
  <section class="rules-view" aria-labelledby="rules-title">
    <header class="page-head">
      <div>
        <h1 id="rules-title">售后规则</h1>
        <p class="page-sub">
          确定性规则引擎 · 当前版本 {{ catalog.ruleVersion }}。Agent 只负责解释预判结果，不修改规则，也不执行退款。
        </p>
      </div>
      <RouterLink to="/portal/chat" class="btn">
        去顾客端验证
      </RouterLink>
    </header>

    <section class="kpis" aria-label="规则引擎概况">
      <div class="kpi">
        <p class="kpi-label">已启用规则</p>
        <p class="kpi-value">{{ enabledCount }}<small>/ {{ catalog.rules.length }} 条</small></p>
        <p class="kpi-delta">{{ disabledCount }} 条未启用，停用后立即跳过</p>
      </div>
      <div class="kpi">
        <p class="kpi-label">近 14 天资格预判调用</p>
        <p class="kpi-value">{{ formatInteger(eligibilityTool?.calls ?? 0) }}<small>次</small></p>
        <p class="kpi-delta">失败 {{ eligibilityTool?.failures ?? 0 }} 次，均写入工具审计</p>
      </div>
      <div class="kpi">
        <p class="kpi-label">平均规则判断耗时</p>
        <p class="kpi-value">{{ eligibilityTool?.avgDurationMs ?? 0 }}<small>ms</small></p>
        <p class="kpi-delta">不调用大模型，结果可复现</p>
      </div>
    </section>

    <div class="rules-grid">
      <section class="panel rules-panel" aria-labelledby="rule-list-title">
        <header class="panel-head">
          <h2 id="rule-list-title">规则清单</h2>
          <span class="panel-note">点击规则查看条件与结果；开关立即生效</span>
        </header>

        <ul class="rule-list">
          <li
            v-for="rule in catalog.rules"
            :key="rule.id"
            class="rule-row"
            :class="{ selected: rule.id === selectedId, disabled: !rule.enabled }"
          >
            <button type="button" class="rule-select" :aria-pressed="rule.id === selectedId" @click="selectRule(rule.id)">
              <span class="rule-copy">
                <strong>{{ rule.title }}</strong>
                <span class="rule-meta">
                  <code>{{ rule.code }}</code>
                  <span aria-hidden="true">·</span>
                  <span>{{ rule.category }}</span>
                  <span aria-hidden="true">·</span>
                  <span>{{ rule.version }}</span>
                </span>
              </span>
              <span class="pill sm" :class="rule.enabled ? 'pos' : ''">{{ rule.enabled ? '已启用' : '未启用' }}</span>
            </button>
            <label class="switch-cell" :title="rule.enabled ? '点击停用' : '点击启用'">
              <span class="sr-only">{{ rule.enabled ? `停用规则 ${rule.code}` : `启用规则 ${rule.code}` }}</span>
              <input
                type="checkbox"
                class="switch"
                :checked="rule.enabled"
                :aria-label="rule.enabled ? `停用规则 ${rule.code}` : `启用规则 ${rule.code}`"
                @change="onToggle(rule)"
              />
            </label>
          </li>
        </ul>
      </section>

      <aside class="panel rule-detail" aria-label="规则详情">
        <template v-if="selectedRule">
          <header class="detail-head">
            <div class="detail-heading">
              <span class="detail-kicker">{{ selectedRule.category }} · {{ selectedRule.version }}</span>
              <code class="detail-code">{{ selectedRule.code }}</code>
              <h2>{{ selectedRule.title }}</h2>
            </div>
            <span class="pill" :class="selectedRule.enabled ? 'pos' : ''">{{ selectedRule.enabled ? '已启用' : '未启用' }}</span>
          </header>

          <div v-if="!selectedRule.enabled" class="notice" role="status">
            <CircleAlert :size="15" aria-hidden="true" />
            <p>这条规则目前未启用，不参与资格预判。启用后下一次对话会立即按新配置判断。</p>
          </div>
          <div v-else class="notice ok" role="status">
            <CircleCheck :size="15" aria-hidden="true" />
            <p>这条规则已启用，当前对话中的资格预判会按它执行。</p>
          </div>

          <section class="rule-section" aria-labelledby="when-title">
            <h3 id="when-title" class="rule-section-title">触发条件</h3>
            <p class="rule-box">{{ selectedRule.when }}</p>
          </section>

          <section class="rule-section" aria-labelledby="result-title">
            <h3 id="result-title" class="rule-section-title">判定结果</h3>
            <p class="rule-box">{{ selectedRule.result }}</p>
          </section>

          <section class="rule-section" aria-labelledby="verify-title">
            <h3 id="verify-title" class="rule-section-title">在对话里怎么验证</h3>
            <div class="verify-box">
              <p>{{ VERIFY_HINTS[selectedRule.code] ?? '在顾客端描述对应场景，资格预判卡片会显示命中或跳过的规则。' }}</p>
              <RouterLink to="/portal/chat" class="link">
                打开顾客端在线售后
              </RouterLink>
            </div>
          </section>

          <dl class="meta-grid">
            <div>
              <dt>规则版本</dt>
              <dd>{{ catalog.ruleVersion }}</dd>
            </div>
            <div>
              <dt>当前状态</dt>
              <dd>{{ selectedRule.enabled ? '已启用' : '未启用' }}</dd>
            </div>
            <div>
              <dt>最近修改人</dt>
              <dd>{{ selectedRule.updatedBy }}</dd>
            </div>
            <div>
              <dt>最近修改时间</dt>
              <dd>{{ dateTimeOf(selectedRule.updatedAt) }}</dd>
            </div>
          </dl>

          <p class="detail-footnote">
            规则判断不依赖大模型，输出包含命中的规则编码与版本；资格预判不等于最终审核结果，例外与争议由人工复核。
          </p>
        </template>
        <EmptyState v-else title="选择一条规则" description="从左侧规则清单选择规则后，这里会显示触发条件、判定结果与验证方式。" />
      </aside>
    </div>
  </section>
</template>

<style scoped>
.rules-view {
  padding: 24px;
}

.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 18px;
}

.page-head h1 {
  font-size: var(--fs-title);
  font-weight: 600;
  letter-spacing: -0.01em;
}

.page-sub {
  max-width: 78ch;
  margin-top: 4px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.kpis {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin-bottom: 24px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.kpi {
  min-width: 0;
  padding: 14px 20px 13px;
}

.kpi + .kpi {
  border-left: 1px solid var(--border);
}

.kpi-label {
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
}

.kpi-value {
  margin-top: 4px;
  font-size: 26px;
  font-weight: 400;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}

.kpi-value small {
  margin-left: 3px;
  color: var(--muted);
  font-size: 12.5px;
}

.kpi-delta {
  margin-top: 4px;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.45;
}

.rules-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 420px;
  gap: 24px;
  align-items: start;
}

.panel {
  min-width: 0;
  padding: 18px 20px 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.panel-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.panel-head h2 {
  font-size: var(--fs-section);
  font-weight: 600;
}

.panel-note {
  color: var(--faint);
  font-size: 12px;
  text-align: right;
}

.rule-list {
  display: grid;
  gap: 2px;
}

.rule-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px 4px 4px;
  border-radius: 8px;
  transition: background-color var(--t-hover) ease;
}

.rule-row:hover {
  background: var(--raised);
}

.rule-row.selected {
  background: var(--active);
  box-shadow: inset 2px 0 0 var(--accent);
}

.rule-select {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 6px 8px 8px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text);
  text-align: left;
}

.rule-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 2px;
}

.rule-copy strong {
  font-size: 13.5px;
  font-weight: 500;
  line-height: 1.45;
}

.rule-row.disabled .rule-copy strong {
  color: var(--muted);
}

.rule-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  color: var(--faint);
  font-size: 11.5px;
  line-height: 1.4;
}

.rule-meta code {
  color: var(--muted);
  font-size: 11.5px;
}

.switch-cell {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  border-radius: 8px;
  cursor: pointer;
}

.rule-detail {
  position: sticky;
  top: 68px;
  display: grid;
  gap: 14px;
  padding: 18px 20px 20px;
}

.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.detail-heading {
  min-width: 0;
  display: grid;
  gap: 2px;
}

.detail-kicker {
  color: var(--faint);
  font-size: 12px;
}

.detail-code {
  color: var(--accent-strong);
  font-size: 12px;
  font-weight: 500;
}

.detail-heading h2 {
  margin-top: 2px;
  font-size: 18px;
  font-weight: 600;
  line-height: 1.4;
}

.notice {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 9px 10px;
  border: 1px solid var(--pill-warning-bg);
  border-radius: 8px;
  background: var(--pill-warning-bg);
  color: var(--pill-warning-ink);
  font-size: 12px;
  line-height: 1.55;
}

.notice > svg {
  flex: none;
  margin-top: 2px;
}

.notice.ok {
  border-color: #d3eadc;
  background: var(--pill-positive-bg);
  color: var(--pill-positive-ink);
}

.rule-section {
  display: grid;
  gap: 6px;
}

.rule-section-title {
  color: var(--muted);
  font-size: 12.5px;
  font-weight: 600;
}

.rule-box {
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--raised);
  color: var(--text);
  font-size: 13px;
  line-height: 1.65;
}

.verify-box {
  display: grid;
  gap: 7px;
  padding: 11px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.verify-box p {
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.65;
}

.verify-box .link {
  font-size: 12.5px;
  justify-self: start;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 20px;
  padding: 2px 0;
  border-top: 1px solid var(--rule);
  border-bottom: 1px solid var(--rule);
}

.meta-grid > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  min-height: 32px;
  padding: 7px 0;
  font-size: 12px;
  line-height: 1.5;
}

.meta-grid dt {
  flex: none;
  color: var(--faint);
}

.meta-grid dd {
  min-width: 0;
  text-align: right;
  overflow-wrap: anywhere;
}

.detail-footnote {
  color: var(--faint);
  font-size: 11.5px;
  line-height: 1.6;
}

@media (max-width: 1180px) {
  .rules-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .rule-detail {
    position: static;
  }
}

@media (max-width: 760px) {
  .rules-view {
    padding: 16px;
  }

  .page-head h1 {
    font-size: 20px;
  }

  .kpis {
    grid-template-columns: minmax(0, 1fr);
  }

  .kpi + .kpi {
    border-left: 0;
    border-top: 1px solid var(--border);
  }

  .panel-note {
    display: none;
  }

  .panel {
    padding: 16px;
  }

  .rule-detail {
    padding: 16px;
  }

  .meta-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
