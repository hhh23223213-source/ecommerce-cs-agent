<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { CircleAlert, CircleCheck, FileText, Plus, Power, Search } from '@lucide/vue'
import AppModal from '@/components/AppModal.vue'
import EmptyState from '@/components/EmptyState.vue'
import { useCatalogStore, type NewDocInput } from '@/stores/catalog'
import { useUiStore } from '@/stores/ui'
import type { Citation, DocCategory, DocStatus, KnowledgeDoc } from '@/types/domain'
import { api } from '@/api'
import { dateTimeOf, formatInteger } from '@/domain/format'

type DocFilter = 'all' | 'effective' | 'pending' | 'inactive'

const route = useRoute()
const router = useRouter()
const catalog = useCatalogStore()
const ui = useUiStore()

const filter = ref<DocFilter>('all')
const selectedId = ref('')
const uploadOpen = ref(false)
const formError = ref('')
const probeQuery = ref('耳机 拆封 能退吗')

const categories: DocCategory[] = ['退换货', '数码', '家电', '物流', '退款', '活动']

const newDoc = reactive<NewDocInput>({
  title: '',
  category: '退换货',
  version: 'v1.0',
  effectiveAt: '2026-12-29',
  content: '',
  keywords: '',
  source: '店铺运营通知',
})

const filters = computed<Array<{ key: DocFilter; label: string; count: number }>>(() => [
  { key: 'all', label: '全部', count: catalog.docs.length },
  { key: 'effective', label: '已生效', count: effectiveDocs.value.length },
  {
    key: 'pending',
    label: '待发布',
    count: catalog.docs.filter((doc) => doc.status === '草稿' || doc.status === '索引中').length,
  },
  { key: 'inactive', label: '已停用', count: catalog.docs.filter((doc) => doc.status === '已停用').length },
])

const effectiveDocs = computed(() => catalog.docs.filter((doc) => doc.status === '已生效'))

const filteredDocs = computed<KnowledgeDoc[]>(() => {
  if (filter.value === 'effective') return catalog.docs.filter((doc) => doc.status === '已生效')
  if (filter.value === 'pending') return catalog.docs.filter((doc) => doc.status === '草稿' || doc.status === '索引中')
  if (filter.value === 'inactive') return catalog.docs.filter((doc) => doc.status === '已停用')
  return catalog.docs
})

const selectedDoc = computed<KnowledgeDoc | null>(
  () => catalog.docs.find((doc) => doc.id === selectedId.value) ?? null,
)

const pendingCount = computed(
  () => catalog.docs.filter((doc) => doc.status === '草稿' || doc.status === '索引中').length,
)

const totalUsage = computed(() =>
  effectiveDocs.value.reduce((sum, doc) => sum + doc.usageCount, 0),
)

const probeTitle = computed(() => `“${probeQuery.value.trim() || '—'}”`)
const probeHits = ref<Citation[]>([])
const probeLoading = ref(false)
const probeNote = ref('混合检索 · 关键词 + 向量')
const probeThreshold = computed(() => catalog.retrieval?.minRelevance ?? 0.74)
let probeSeq = 0
let probeTimer: number | null = null

async function runProbe(query: string): Promise<void> {
  const trimmed = query.trim()
  if (!trimmed) {
    probeHits.value = []
    probeLoading.value = false
    return
  }
  const token = ++probeSeq
  probeLoading.value = true
  try {
    const response = await api.searchKnowledge(trimmed, 3)
    if (token !== probeSeq) return
    probeHits.value = response.hits
    probeNote.value = response.hybrid
      ? '混合检索 · 关键词 + 向量'
      : '关键词检索 · 向量服务未参与'
  } catch {
    if (token !== probeSeq) return
    probeHits.value = []
    probeNote.value = '检索服务暂时不可用'
  } finally {
    if (token === probeSeq) probeLoading.value = false
  }
}

watch(probeQuery, (value) => {
  if (probeTimer !== null) window.clearTimeout(probeTimer)
  probeTimer = window.setTimeout(() => {
    void runProbe(value)
  }, 220)
})

onMounted(() => {
  void runProbe(probeQuery.value)
})

onUnmounted(() => {
  if (probeTimer !== null) window.clearTimeout(probeTimer)
})

function docStatusTone(status: DocStatus): 'pos' | 'accent' | 'warn' | '' {
  if (status === '已生效') return 'pos'
  if (status === '索引中') return 'accent'
  if (status === '草稿') return 'warn'
  return ''
}

function setFilter(key: DocFilter): void {
  filter.value = key
  if (!filteredDocs.value.some((doc) => doc.id === selectedId.value)) {
    const first = filteredDocs.value[0]
    if (first) selectDoc(first.id, false)
  }
}

function selectDoc(docId: string, updateQuery = true): void {
  selectedId.value = docId
  if (updateQuery && route.query.doc !== docId) {
    void router.replace({ path: '/admin/knowledge', query: { doc: docId } })
  }
}

function syncFromQuery(): void {
  const value = route.query.doc
  const wanted = typeof value === 'string' ? value : null
  if (wanted && catalog.docs.some((doc) => doc.id === wanted)) {
    selectedId.value = wanted
    if (!filteredDocs.value.some((doc) => doc.id === wanted)) filter.value = 'all'
    return
  }
  if (!filteredDocs.value.some((doc) => doc.id === selectedId.value)) {
    selectedId.value = filteredDocs.value[0]?.id ?? ''
  }
}

watch(
  () => [route.query.doc, catalog.docs.length, filter.value],
  () => syncFromQuery(),
  { immediate: true },
)

function keepSelectedVisible(): void {
  filter.value = 'all'
}

async function publishDoc(doc: KnowledgeDoc): Promise<void> {
  try {
    const response = await catalog.setDocStatus(doc.id, '已生效')
    keepSelectedVisible()
    const index = response.index
    const suffix = index ? `，${index.embedded_chunks}/${index.total_chunks} 个切片已向量化` : ''
    const warning = index?.warning ? `（${index.warning}）` : ''
    ui.notify(
      `《${doc.title}》已生效${suffix}，后续检索会引用 ${response.document.version}${warning}`,
      index?.warning ? 'info' : 'success',
    )
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '发布文档失败', 'error')
  }
}

async function disableDoc(doc: KnowledgeDoc): Promise<void> {
  try {
    await catalog.setDocStatus(doc.id, '已停用')
    keepSelectedVisible()
    ui.notify(`《${doc.title}》已停用，不再参与检索`, 'info')
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '停用文档失败', 'error')
  }
}

async function enableDoc(doc: KnowledgeDoc): Promise<void> {
  try {
    const response = await catalog.setDocStatus(doc.id, '已生效')
    keepSelectedVisible()
    const suffix = response.index ? `，${response.index.embedded_chunks}/${response.index.total_chunks} 个切片已向量化` : ''
    ui.notify(`《${doc.title}》已重新启用${suffix}`, 'success')
  } catch (error) {
    ui.notify(error instanceof Error ? error.message : '启用文档失败', 'error')
  }
}

function openUpload(): void {
  formError.value = ''
  uploadOpen.value = true
}

const uploading = ref(false)

async function submitUpload(): Promise<void> {
  formError.value = ''
  if (uploading.value) return
  if (!newDoc.title.trim()) {
    formError.value = '请填写文档标题。'
    return
  }
  if (newDoc.content.trim().length < 20) {
    formError.value = '请填写至少 20 个字的政策正文，方便切分为可检索片段。'
    return
  }
  uploading.value = true
  try {
    const created = await catalog.addDoc({ ...newDoc })
    uploadOpen.value = false
    filter.value = 'all'
    selectDoc(created.id)
    ui.notify(`《${created.title}》已切分为 ${created.sections.length} 个片段，完成索引后生效`, 'success')
    newDoc.title = ''
    newDoc.content = ''
    newDoc.keywords = ''
    newDoc.version = 'v1.0'
    newDoc.category = '退换货'
    newDoc.source = '店铺运营通知'
  } catch (error) {
    formError.value = error instanceof Error ? error.message : '上传失败，请稍后重试'
  } finally {
    uploading.value = false
  }
}

function applyProbe(hit: { docId: string }): void {
  filter.value = 'all'
  selectDoc(hit.docId)
}
</script>

<template>
  <section class="knowledge" aria-labelledby="kb-title">
    <header class="page-head">
      <div>
        <h1 id="kb-title">知识库</h1>
        <p class="page-sub">
          {{ effectiveDocs.length }} 篇文档已生效、{{ catalog.effectiveChunkCount }} 个有效切片；草稿与已停用文档不会进入检索。
        </p>
      </div>
      <button type="button" class="btn primary" @click="openUpload">
        <Plus :size="15" aria-hidden="true" />
        上传文档
      </button>
    </header>

    <section class="kpis" aria-label="知识库概况">
      <div class="kpi">
        <p class="kpi-label">已生效文档</p>
        <p class="kpi-value">{{ effectiveDocs.length }}<small>篇</small></p>
      </div>
      <div class="kpi">
        <p class="kpi-label">有效切片</p>
        <p class="kpi-value">{{ catalog.effectiveChunkCount }}<small>片</small></p>
      </div>
      <div class="kpi">
        <p class="kpi-label">待发布 / 索引中</p>
        <p class="kpi-value">{{ pendingCount }}<small>篇</small></p>
      </div>
      <div class="kpi">
        <p class="kpi-label">近 14 天片段引用</p>
        <p class="kpi-value">{{ formatInteger(totalUsage) }}<small>次</small></p>
      </div>
    </section>

    <div class="kb-grid">
      <div class="kb-left">
        <section class="panel docs-panel" aria-labelledby="docs-title">
          <header class="panel-head docs-head">
            <h2 id="docs-title">政策文档</h2>
            <span class="panel-note">共 {{ filteredDocs.length }} 篇</span>
          </header>
          <div class="tabs doc-tabs" role="tablist" aria-label="文档状态筛选">
            <button
              v-for="item in filters"
              :key="item.key"
              type="button"
              class="tab"
              role="tab"
              :aria-selected="filter === item.key"
              @click="setFilter(item.key)"
            >
              {{ item.label }}
              <span class="tab-count">{{ item.count }}</span>
            </button>
          </div>

          <div class="table-wrap desktop-table">
            <table class="table docs-table">
              <thead>
                <tr>
                  <th>文档</th>
                  <th>版本</th>
                  <th>状态</th>
                  <th class="n">切片</th>
                  <th class="n">近 14 天引用</th>
                  <th>更新</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="doc in filteredDocs"
                  :key="doc.id"
                  class="clickable"
                  :aria-selected="doc.id === selectedId"
                  tabindex="0"
                  @click="selectDoc(doc.id)"
                  @keydown.enter="selectDoc(doc.id)"
                >
                  <td>
                    <span class="cell-main doc-name">{{ doc.title }}</span>
                    <span class="cell-sub">{{ doc.category }} · {{ doc.source }}</span>
                  </td>
                  <td class="mono">{{ doc.version }}</td>
                  <td>
                    <span class="pill sm" :class="docStatusTone(doc.status)">{{ doc.status }}</span>
                  </td>
                  <td class="n num">{{ doc.sections.length }}</td>
                  <td class="n num">{{ doc.status === '已生效' ? formatInteger(doc.usageCount) : '—' }}</td>
                  <td class="num date-cell">{{ dateTimeOf(doc.updatedAt) }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <ul v-if="filteredDocs.length > 0" class="doc-cards mobile-cards">
            <li v-for="doc in filteredDocs" :key="doc.id">
              <button
                type="button"
                class="doc-card"
                :class="{ selected: doc.id === selectedId }"
                :aria-pressed="doc.id === selectedId"
                @click="selectDoc(doc.id)"
              >
                <span class="doc-card-top">
                  <strong>{{ doc.title }}</strong>
                  <span class="pill sm" :class="docStatusTone(doc.status)">{{ doc.status }}</span>
                </span>
                <span class="doc-card-sub">
                  {{ doc.category }} · {{ doc.version }} · {{ doc.sections.length }} 个切片 · {{ doc.status === '已生效' ? `${formatInteger(doc.usageCount)} 次引用` : '未参与检索' }}
                </span>
              </button>
            </li>
          </ul>
          <EmptyState
            v-if="filteredDocs.length === 0"
            class="docs-empty"
            title="这个状态下没有文档"
            description="切换上方的状态筛选，或上传一篇新的售后政策文档。"
          />
        </section>

        <section class="panel probe-panel" aria-labelledby="probe-title">
          <header class="panel-head">
            <div>
              <h2 id="probe-title">检索测试</h2>
              <p class="panel-sub">只检索「已生效」文档，相关度阈值 ≥ {{ probeThreshold.toFixed(2) }}</p>
            </div>
            <span class="panel-note">{{ probeLoading ? '检索中…' : probeNote }}</span>
          </header>
          <label class="input-icon probe-input">
            <Search aria-hidden="true" />
            <input
              v-model="probeQuery"
              class="input search-input"
              type="search"
              placeholder="输入一个客户问题，例如：耳机拆封能退吗"
              aria-label="输入检索测试问题"
            />
          </label>

          <ul v-if="probeHits.length > 0" class="probe-results">
            <li v-for="hit in probeHits" :key="`${hit.docId}-${hit.chunkId}`">
              <button type="button" class="probe-hit" @click="applyProbe(hit)">
                <span class="probe-hit-main">
                  <strong>《{{ hit.docTitle }}》{{ hit.version }}</strong>
                  <span>{{ hit.section }}</span>
                  <em>{{ hit.snippet }}</em>
                </span>
                <span class="probe-score mono">{{ hit.score.toFixed(2) }}</span>
              </button>
            </li>
          </ul>
          <div v-else class="probe-empty">
            <CircleAlert :size="15" aria-hidden="true" />
            <p>
              检索词{{ probeTitle }}没有命中达到阈值的已生效片段；正式环境会返回「未检索到可靠依据」，不凭空回答，并建议转人工确认。
            </p>
          </div>
        </section>
      </div>

      <aside class="panel doc-detail" aria-label="文档详情与切片预览">
        <template v-if="selectedDoc">
          <header class="detail-head">
            <div class="detail-heading">
              <span class="detail-kicker">{{ selectedDoc.category }} · {{ selectedDoc.version }}</span>
              <h2>{{ selectedDoc.title }}</h2>
            </div>
            <span class="pill" :class="docStatusTone(selectedDoc.status)">{{ selectedDoc.status }}</span>
          </header>

          <div v-if="selectedDoc.status === '草稿'" class="notice" role="status">
            <CircleAlert :size="15" aria-hidden="true" />
            <p>草稿文档不会进入检索，Agent 无法引用。发布并生效后，切片才会参与召回。</p>
          </div>
          <div v-else-if="selectedDoc.status === '已停用'" class="notice muted" role="status">
            <Power :size="15" aria-hidden="true" />
            <p>文档已停用，不再参与检索；历史引用仍可在工单审计里查看。</p>
          </div>
          <div v-else-if="selectedDoc.status === '索引中'" class="notice" role="status">
            <CircleAlert :size="15" aria-hidden="true" />
            <p>已切分为 {{ selectedDoc.sections.length }} 个片段，完成索引并生效后才会参与检索。</p>
          </div>
          <div v-else class="notice ok" role="status">
            <CircleCheck :size="15" aria-hidden="true" />
            <p>已生效：{{ selectedDoc.version }} 参与检索，本次共 {{ selectedDoc.sections.length }} 个切片。</p>
          </div>

          <div class="detail-actions">
            <button
              v-if="selectedDoc.status === '草稿' || selectedDoc.status === '索引中'"
              type="button"
              class="btn subtle sm"
              @click="publishDoc(selectedDoc)"
            >
              {{ selectedDoc.status === '草稿' ? '发布并生效' : '完成索引并生效' }}
            </button>
            <button
              v-if="selectedDoc.status === '已生效'"
              type="button"
              class="btn sm"
              @click="disableDoc(selectedDoc)"
            >
              <Power :size="14" aria-hidden="true" />
              停用文档
            </button>
            <button
              v-if="selectedDoc.status === '已停用'"
              type="button"
              class="btn subtle sm"
              @click="enableDoc(selectedDoc)"
            >
              重新启用
            </button>
            <span class="detail-usage">
              {{ selectedDoc.status === '已生效' ? `近 14 天被引用 ${formatInteger(selectedDoc.usageCount)} 次` : '当前不参与检索' }}
            </span>
          </div>

          <dl class="meta-grid">
            <div>
              <dt>来源</dt>
              <dd>{{ selectedDoc.source }}</dd>
            </div>
            <div>
              <dt>负责人</dt>
              <dd>{{ selectedDoc.owner }}</dd>
            </div>
            <div>
              <dt>生效日期</dt>
              <dd>{{ selectedDoc.effectiveAt }}</dd>
            </div>
            <div>
              <dt>最近更新</dt>
              <dd>{{ dateTimeOf(selectedDoc.updatedAt) }}</dd>
            </div>
          </dl>

          <section class="chunk-section" aria-labelledby="chunk-title">
            <div class="chunk-head">
              <h3 id="chunk-title">切片预览</h3>
              <span>{{ selectedDoc.sections.length }} 个片段</span>
            </div>
            <ol class="chunk-list">
              <li v-for="section in selectedDoc.sections" :key="section.id" class="chunk">
                <div class="chunk-top">
                  <strong>{{ section.heading }}</strong>
                  <code>{{ section.id }}</code>
                </div>
                <p class="chunk-text">{{ section.text }}</p>
                <div class="chunk-terms">
                  <span v-for="term in section.terms.slice(0, 8)" :key="term">{{ term }}</span>
                  <em>{{ section.text.length }} 字</em>
                </div>
              </li>
            </ol>
          </section>

          <p class="detail-footnote">
            切片会随文档版本保存；停用或草稿状态不会参与召回。引用时同时记录文档标题、版本、小节与相关度。
          </p>
        </template>
        <EmptyState v-else title="选择一篇文档" description="从左侧列表选择文档后，这里会显示元数据与切片预览。" />
      </aside>
    </div>

    <AppModal
      v-if="uploadOpen"
      title="上传政策文档"
      subtitle="上传后按空行与 ## 小标题切分为片段，状态为「索引中」，完成索引后才参与检索。"
      size="wide"
      @close="uploadOpen = false"
    >
      <form class="upload-form" @submit.prevent="submitUpload">
        <div class="form-row two">
          <label class="field">
            <span class="field-label">文档标题</span>
            <input v-model="newDoc.title" class="input" type="text" placeholder="例如：大促赠品与价保补充说明" />
          </label>
          <label class="field">
            <span class="field-label">分类</span>
            <select v-model="newDoc.category" class="select">
              <option v-for="category in categories" :key="category" :value="category">{{ category }}</option>
            </select>
          </label>
        </div>
        <div class="form-row three">
          <label class="field">
            <span class="field-label">版本</span>
            <input v-model="newDoc.version" class="input" type="text" placeholder="v1.0" />
          </label>
          <label class="field">
            <span class="field-label">生效日期</span>
            <input v-model="newDoc.effectiveAt" class="input" type="date" />
          </label>
          <label class="field">
            <span class="field-label">来源</span>
            <input v-model="newDoc.source" class="input" type="text" placeholder="店铺运营通知" />
          </label>
        </div>
        <label class="field">
          <span class="field-label">检索关键词</span>
          <input v-model="newDoc.keywords" class="input" type="text" placeholder="用逗号分隔，例如：赠品, 折抵, 价保, 活动" />
          <span class="hint">用于关键词匹配，至少 2 个字，逗号或空格分隔；切片向量由后端 embedding 模型生成。</span>
        </label>
        <label class="field">
          <span class="field-label">政策正文</span>
          <textarea
            v-model="newDoc.content"
            class="textarea"
            rows="7"
            placeholder="例如：&#10;## 赠品退回&#10;活动订单申请退货时，已随单发出的赠品需一并退回；赠品已拆封使用或缺失的，按赠品标价的 50% 折抵退款金额。&#10;&#10;## 价保补差&#10;活动商品签收后 7 日内出现店铺直降的，可申请一次价保补差。"
          ></textarea>
          <span class="hint">建议用 ## 小标题分段，每段 200–500 字；保存时会按标题切分。</span>
        </label>
        <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
        <div class="upload-foot">
          <span class="upload-hint">上传后写入后端 SQLite；生效时调用向量模型为切片生成 embedding。</span>
          <div class="upload-actions">
            <button type="button" class="btn" @click="uploadOpen = false">取消</button>
            <button type="submit" class="btn primary" :disabled="uploading">
              <FileText :size="14" aria-hidden="true" />
              {{ uploading ? '正在上传…' : '上传并切分' }}
            </button>
          </div>
        </div>
      </form>
    </AppModal>
  </section>
</template>

<style scoped>
.knowledge {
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
  max-width: 76ch;
  margin-top: 4px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.kpis {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  margin-bottom: 24px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.kpi {
  min-width: 0;
  padding: 13px 20px 12px;
}

.kpi + .kpi {
  border-left: 1px solid var(--border);
}

.kpi-label {
  color: var(--muted);
  font-size: 12.5px;
  font-weight: 500;
}

.kpi-value {
  margin-top: 3px;
  font-size: 24px;
  font-weight: 400;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}

.kpi-value small {
  margin-left: 3px;
  color: var(--muted);
  font-size: 12px;
}

.kb-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 420px;
  gap: 24px;
  align-items: start;
}

.kb-left {
  display: grid;
  gap: 24px;
  min-width: 0;
}

.panel {
  padding: 18px 20px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
  min-width: 0;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.panel-head h2 {
  font-size: var(--fs-section);
  font-weight: 600;
}

.panel-sub {
  margin-top: 2px;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.5;
}

.panel-note {
  color: var(--faint);
  font-size: 12px;
  white-space: nowrap;
}

.docs-head {
  margin-bottom: 4px;
}

.doc-tabs {
  margin-bottom: 6px;
  gap: 20px;
}

.docs-table th {
  padding: 0 8px;
  font-size: 12px;
}

.docs-table td {
  padding: 11px 8px;
  font-size: 12.5px;
}

.docs-table th:first-child,
.docs-table td:first-child {
  padding-left: 0;
}

.docs-table th:last-child,
.docs-table td:last-child {
  padding-right: 0;
}

.docs-table tbody tr:focus-visible {
  outline-offset: -2px;
}

.doc-name {
  font-size: 13px;
  font-weight: 500;
}

.date-cell {
  color: var(--muted);
  white-space: nowrap;
}

.docs-empty {
  margin-top: 10px;
}

.mobile-cards {
  display: none;
}

.probe-input {
  margin-bottom: 10px;
}

.probe-input .search-input {
  height: 36px;
}

.probe-results {
  display: grid;
  gap: 4px;
}

.probe-hit {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  padding: 9px 10px;
  border: 0;
  border-radius: 8px;
  background: var(--raised);
  text-align: left;
  transition: background-color var(--t-hover) ease;
}

.probe-hit:hover {
  background: var(--active);
}

.probe-hit-main {
  min-width: 0;
  display: grid;
  gap: 2px;
}

.probe-hit-main strong {
  font-size: 12.5px;
  font-weight: 600;
  line-height: 1.45;
}

.probe-hit-main span {
  color: var(--muted);
  font-size: 13px;
}

.probe-hit-main em {
  color: var(--faint);
  font-size: 13px;
  font-style: normal;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.probe-score {
  flex: none;
  color: var(--accent-strong);
  font-size: 12px;
  font-weight: 500;
}

.probe-empty {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 11px 12px;
  border: 1px dashed var(--control);
  border-radius: 8px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.6;
}

.probe-empty svg {
  flex: none;
  margin-top: 2px;
  color: var(--warning);
}

/* detail */
.doc-detail {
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
  line-height: 1.4;
}

.detail-heading h2 {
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

.notice.muted {
  border-color: var(--border);
  background: var(--raised);
  color: var(--muted);
}

.notice.ok {
  border-color: #d3eadc;
  background: var(--pill-positive-bg);
  color: var(--pill-positive-ink);
}

.detail-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.detail-usage {
  margin-left: auto;
  color: var(--faint);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 20px;
  padding: 4px 0;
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

.chunk-section {
  display: grid;
  gap: 8px;
}

.chunk-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.chunk-head h3 {
  font-size: 13px;
  font-weight: 600;
}

.chunk-head span {
  color: var(--faint);
  font-size: 12px;
}

.chunk-list {
  display: grid;
  gap: 8px;
}

.chunk {
  display: grid;
  gap: 5px;
  padding: 10px 11px;
  border-radius: 8px;
  background: var(--raised);
}

.chunk-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.chunk-top strong {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.45;
}

.chunk-top code {
  flex: none;
  color: var(--faint);
  font-size: 10.5px;
}

.chunk-text {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.chunk-terms {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 1px;
}

.chunk-terms span {
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--surface);
  color: var(--faint);
  font-size: 10.5px;
  line-height: 1.5;
}

.chunk-terms em {
  margin-left: auto;
  color: var(--faint);
  font-size: 10.5px;
  font-style: normal;
  white-space: nowrap;
}

.detail-footnote {
  color: var(--faint);
  font-size: 11.5px;
  line-height: 1.6;
}

/* upload modal */
.upload-form {
  display: grid;
  gap: 14px;
}

.form-row {
  display: grid;
  gap: 12px;
}

.form-row.two {
  grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr);
}

.form-row.three {
  grid-template-columns: 0.7fr 1fr 1.3fr;
}

.form-error {
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--pill-negative-bg);
  color: var(--pill-negative-ink);
  font-size: 12.5px;
}

.upload-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding-top: 4px;
}

.upload-hint {
  color: var(--faint);
  font-size: 11.5px;
  line-height: 1.5;
}

.upload-actions {
  display: flex;
  gap: 8px;
  margin-left: auto;
}

@media (max-width: 1180px) {
  .kb-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .doc-detail {
    position: static;
    scroll-margin-top: 64px;
  }
}

@media (max-width: 760px) {
  .knowledge {
    padding: 16px;
  }

  .page-head h1 {
    font-size: 20px;
  }

  .kpis {
    grid-auto-flow: row;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .kpi + .kpi {
    border-left: 0;
  }

  .kpi:nth-child(even) {
    border-left: 1px solid var(--border);
  }

  .kpi:nth-child(n + 3) {
    border-top: 1px solid var(--border);
  }

  .desktop-table {
    display: none;
  }

  .mobile-cards {
    display: grid;
    gap: 2px;
    margin-top: 8px;
  }

  .doc-card {
    position: relative;
    display: grid;
    gap: 4px;
    width: 100%;
    padding: 10px 8px 10px 11px;
    border: 0;
    border-radius: 8px;
    background: transparent;
    text-align: left;
  }

  .doc-card:hover {
    background: var(--raised);
  }

  .doc-card.selected {
    background: var(--active);
  }

  .doc-card.selected::before {
    content: '';
    position: absolute;
    top: 9px;
    bottom: 9px;
    left: 0;
    width: 2px;
    border-radius: 2px;
    background: var(--accent);
  }

  .doc-card-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 8px;
  }

  .doc-card-top strong {
    font-size: 13px;
    font-weight: 500;
    line-height: 1.5;
  }

  .doc-card-sub {
    color: var(--faint);
    font-size: 13px;
    line-height: 1.5;
  }

  .panel {
    padding: 16px;
  }

  .doc-detail {
    padding: 16px;
  }

  .form-row.two,
  .form-row.three {
    grid-template-columns: minmax(0, 1fr);
  }

  .meta-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
