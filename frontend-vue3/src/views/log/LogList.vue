<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import {
  createDevLog,
  deleteDevLog,
  getDevLog,
  pageDevLog,
  updateDevLog,
  type DevLogQueryParams,
  type DevLogSavePayload
} from '@/api/devLog'
import { pageTag } from '@/api/tag'
import { formatDate, formatDateTime } from '@/utils/datetime'
import MarkdownRenderer from '@/components/MarkdownRenderer.vue'
import { useLogDraftStore } from '@/stores/logDraft'
import type { DevLog, Tag } from '@/types'

// ---------- 常量 ----------
const TYPE_OPTIONS = [
  { label: '学习', value: '学习' },
  { label: '开发', value: '开发' },
  { label: '问题', value: '问题' }
]
const STATUS_OPTIONS = [
  { label: '草稿', value: 'DRAFT' },
  { label: '已发布', value: 'PUBLISHED' }
]

// ---------- 视图与筛选 ----------
const activeView = ref<'table' | 'timeline'>('table')
const filters = reactive({
  type: '' as string,
  tagId: undefined as number | undefined,
  dateRange: [] as string[]
})

/** 由当前筛选条件构造后端分页入参（type/tagId/startTime/endTime） */
function buildParams(pageNum: number, pageSize: number): DevLogQueryParams {
  const params: DevLogQueryParams = { pageNum, pageSize }
  if (filters.type) params.type = filters.type
  if (filters.tagId) params.tagId = filters.tagId
  if (filters.dateRange && filters.dateRange.length === 2) {
    params.startTime = `${filters.dateRange[0]} 00:00:00`
    params.endTime = `${filters.dateRange[1]} 23:59:59`
  }
  return params
}

// 筛选变化：debounce 300ms 后重新拉取当前视图，避免连续选择触发多次请求
let filterTimer: ReturnType<typeof setTimeout> | null = null
function onFilterChange() {
  if (filterTimer) clearTimeout(filterTimer)
  filterTimer = setTimeout(() => reload(), 300)
}

function resetFilters() {
  filters.type = ''
  filters.tagId = undefined
  filters.dateRange = []
  reload()
}

function reload() {
  if (activeView.value === 'table') loadTable()
  else loadTimeline(true)
}

// ---------- 表格视图 ----------
const list = ref<DevLog[]>([])
const loading = ref(false)
const total = ref(0)
const pageNum = ref(1)
const pageSize = ref(10)

async function loadTable() {
  loading.value = true
  try {
    const res = await pageDevLog(buildParams(pageNum.value, pageSize.value))
    list.value = res.records
    total.value = res.total
  } catch {
    // 错误已由响应拦截器统一 ElMessage 提示
  } finally {
    loading.value = false
  }
}

function handlePageChange(p: number) {
  pageNum.value = p
  loadTable()
}

function handleSizeChange(s: number) {
  pageSize.value = s
  pageNum.value = 1
  loadTable()
}

// ---------- 时间线视图 ----------
const TIMELINE_PAGE_SIZE = 20
const timelineLogs = ref<DevLog[]>([])
const timelineLoading = ref(false)
const timelineHasMore = ref(true)
const timelinePage = ref(1)

/** 时间线按「加载更多」加载：只保留已发布（PUBLISHED）日志，后端不按 status 过滤，前端自行过滤 */
async function loadTimeline(reset = false) {
  if (reset) {
    timelinePage.value = 1
    timelineLogs.value = []
    timelineHasMore.value = true
  }
  timelineLoading.value = true
  try {
    const res = await pageDevLog(buildParams(timelinePage.value, TIMELINE_PAGE_SIZE))
    const published = res.records.filter((l) => l.status === 'PUBLISHED')
    timelineLogs.value.push(...published)
    // 后端列表接口不按 status 过滤，total 是「已发布 + 草稿」总数。为保证不漏掉后面几页的已发布日志，
    // 必须翻到所有记录都加载完（已加载条数 >= total）才停止，故 hasMore 用 total 判断；
    // 中间可能遇到「整页都是草稿、点了无新内容」的边界，属预期（前端拿不到单独的已发布计数，只能翻完）。
    timelineHasMore.value = timelinePage.value * TIMELINE_PAGE_SIZE < res.total
    timelinePage.value += 1
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    timelineLoading.value = false
  }
}

/** 按日期分组（yyyy-MM-dd），用于时间线展示 */
const timelineGroups = computed(() => {
  const map = new Map<string, DevLog[]>()
  for (const log of timelineLogs.value) {
    const date = formatDate(log.createTime)
    const arr = map.get(date)
    if (arr) arr.push(log)
    else map.set(date, [log])
  }
  return Array.from(map.entries()).map(([date, logs]) => ({ date, logs }))
})

function onViewChange(value: string | number | boolean | undefined) {
  switchView(value as 'table' | 'timeline')
}

function switchView(view: 'table' | 'timeline') {
  activeView.value = view
  if (view === 'timeline') loadTimeline(true)
  else loadTable()
}

// ---------- 标签远程搜索（筛选 + 表单多选共用） ----------
const tagOptions = ref<Tag[]>([])
const tagLoading = ref(false)
let tagSearchTimer: ReturnType<typeof setTimeout> | null = null

/** 标签分页模糊搜索（debounce），供 el-select remote 调用 */
function searchTags(name: string) {
  if (tagSearchTimer) clearTimeout(tagSearchTimer)
  tagSearchTimer = setTimeout(async () => {
    tagLoading.value = true
    try {
      const res = await pageTag({ pageNum: 1, pageSize: 20, name: name || undefined })
      tagOptions.value = res.records
    } catch {
      // 错误已由响应拦截器统一提示
    } finally {
      tagLoading.value = false
    }
  }, 300)
}

/** 把编辑日志已关联的标签并入选项，避免多选回显只显示 id */
function mergeTags(tags: Tag[]) {
  const map = new Map<number, Tag>(tagOptions.value.map((t) => [t.id, t]))
  for (const t of tags) map.set(t.id, t)
  tagOptions.value = Array.from(map.values())
}

// ---------- 新增 / 编辑 ----------
const dialogVisible = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const editId = ref<number | null>(null)
const submitting = ref(false)
const formRef = ref<FormInstance>()
const form = reactive({
  title: '',
  content: '',
  type: '开发' as string,
  status: 'DRAFT' as string,
  tagIds: [] as number[]
})

// 与后端 DevLogSaveDTO 校验对齐：标题/内容/类型必填，标题 ≤200
const formRules: FormRules = {
  title: [
    { required: true, message: '请输入标题', trigger: 'blur' },
    { max: 200, message: '标题长度不能超过 200', trigger: 'blur' }
  ],
  content: [{ required: true, message: '请输入内容', trigger: 'blur' }],
  type: [{ required: true, message: '请选择类型', trigger: 'change' }],
  status: [{ required: true, message: '请选择状态', trigger: 'change' }]
}

function openCreate() {
  formMode.value = 'create'
  editId.value = null
  Object.assign(form, { title: '', content: '', type: '开发', status: 'DRAFT', tagIds: [] })
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

function openEdit(row: DevLog) {
  formMode.value = 'edit'
  editId.value = row.id
  Object.assign(form, {
    title: row.title,
    content: row.content,
    type: row.type,
    status: row.status,
    tagIds: row.tags.map((t) => t.id)
  })
  mergeTags(row.tags)
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

async function submitForm() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const payload: DevLogSavePayload = {
      title: form.title,
      content: form.content,
      type: form.type,
      status: form.status,
      tagIds: form.tagIds
    }
    if (formMode.value === 'create') {
      await createDevLog(payload)
      ElMessage.success('新增成功')
    } else {
      await updateDevLog(editId.value!, payload)
      ElMessage.success('修改成功')
    }
    dialogVisible.value = false
    reload()
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    submitting.value = false
  }
}

// ---------- 删除 ----------
async function handleDelete(row: DevLog) {
  try {
    await ElMessageBox.confirm(`确定删除日志「${row.title}」吗？删除后不可恢复。`, '删除确认', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning'
    })
  } catch {
    return // 用户取消
  }
  try {
    await deleteDevLog(row.id)
    ElMessage.success('删除成功')
    reload()
  } catch {
    // 错误已由响应拦截器统一提示
  }
}

// ---------- 详情 ----------
const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref<DevLog | null>(null)
async function openDetail(row: DevLog) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  try {
    detail.value = await getDevLog(row.id)
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    detailLoading.value = false
  }
}

// ---------- 展示辅助 ----------
function typeTagType(type: string): 'primary' | 'success' | 'danger' | 'info' {
  const map: Record<string, 'primary' | 'success' | 'danger' | 'info'> = {
    学习: 'primary',
    开发: 'success',
    问题: 'danger'
  }
  return map[type] || 'info'
}

function statusLabel(status: string): string {
  return status === 'PUBLISHED' ? '已发布' : '草稿'
}

function statusTagType(status: string): 'success' | 'info' {
  return status === 'PUBLISHED' ? 'success' : 'info'
}

/** 把 markdown 粗剪成纯文本摘要，用于时间线卡片预览 */
function excerpt(content: string, len = 60): string {
  const plain = content
    .replace(/[#>*`\-\[\]()!]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  return plain.length > len ? plain.slice(0, len) + '…' : plain
}

onMounted(() => {
  loadTable()
  searchTags('')
  // AI 工具页「一键回填」：有未消费的生成日志草稿时，打开新增弹窗并回填 content（title/type 仍需手填）
  const logDraftStore = useLogDraftStore()
  if (logDraftStore.pending) {
    openCreate()
    form.content = logDraftStore.consume()
  }
})
</script>

<template>
  <div class="log-page">
    <!-- 工具栏：筛选 + 视图切换 + 新增 -->
    <div class="toolbar">
      <div class="filters">
        <el-select v-model="filters.type" placeholder="类型" clearable style="width: 120px" @change="onFilterChange">
          <el-option v-for="o in TYPE_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
        </el-select>

        <el-select
          v-model="filters.tagId"
          placeholder="按标签筛选"
          clearable
          filterable
          remote
          :remote-method="searchTags"
          :loading="tagLoading"
          style="width: 180px"
          @change="onFilterChange"
        >
          <el-option v-for="t in tagOptions" :key="t.id" :label="t.name" :value="t.id" />
        </el-select>

        <el-date-picker
          v-model="filters.dateRange"
          type="daterange"
          value-format="YYYY-MM-DD"
          range-separator="至"
          start-placeholder="开始日期"
          end-placeholder="结束日期"
          style="width: 260px"
          @change="onFilterChange"
        />

        <el-button :icon="Refresh" @click="resetFilters">重置</el-button>
      </div>

      <div class="actions">
        <el-radio-group v-model="activeView" @change="onViewChange">
          <el-radio-button value="table">表格</el-radio-button>
          <el-radio-button value="timeline">时间线</el-radio-button>
        </el-radio-group>
        <el-button type="primary" :icon="Plus" @click="openCreate">新增日志</el-button>
      </div>
    </div>

    <!-- 表格视图 -->
    <div v-show="activeView === 'table'" v-loading="loading">
      <el-table :data="list" stripe empty-text="暂无数据" class="table">
        <el-table-column label="标题" min-width="220">
          <template #default="{ row }">
            <el-link type="primary" :underline="false" @click="openDetail(row)">{{ row.title }}</el-link>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="90">
          <template #default="{ row }">
            <el-tag :type="typeTagType(row.type)" size="small">{{ row.type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="标签" min-width="180">
          <template #default="{ row }">
            <el-tag v-for="t in row.tags" :key="t.id" size="small" type="info" class="tag-item">{{ t.name }}</el-tag>
            <span v-if="!row.tags || row.tags.length === 0" class="muted">—</span>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.createTime) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">查看</el-button>
            <el-button link type="primary" @click="openEdit(row)">编辑</el-button>
            <el-button link type="danger" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        class="pagination"
        background
        layout="total, sizes, prev, pager, next"
        :total="total"
        :current-page="pageNum"
        :page-size="pageSize"
        :page-sizes="[10, 20, 50]"
        @current-change="handlePageChange"
        @size-change="handleSizeChange"
      />
    </div>

    <!-- 时间线视图：按日期分组，只展示已发布日志 -->
    <div v-show="activeView === 'timeline'" class="timeline-wrap">
      <!-- 已加载完全部记录仍无已发布日志才显示空态；还有下一页时改为提示继续加载，避免空态与「加载更多」按钮同屏矛盾 -->
      <el-empty
        v-if="timelineGroups.length === 0 && !timelineLoading && !timelineHasMore"
        description="暂无已发布日志"
      />
      <div v-else-if="timelineGroups.length === 0 && !timelineLoading" class="tl-empty-hint">
        前几页暂未发现已发布日志，可点击下方「加载更多」继续查找
      </div>

      <div v-for="group in timelineGroups" :key="group.date" class="tl-group">
        <div class="tl-date">{{ group.date }}</div>
        <el-timeline>
          <el-timeline-item
            v-for="log in group.logs"
            :key="log.id"
            :timestamp="formatDateTime(log.createTime)"
            placement="top"
          >
            <el-card shadow="hover" class="tl-card" @click="openDetail(log)">
              <div class="tl-title">{{ log.title }}</div>
              <div class="tl-meta">
                <el-tag :type="typeTagType(log.type)" size="small">{{ log.type }}</el-tag>
                <el-tag v-for="t in log.tags" :key="t.id" size="small" type="info" class="tag-item">{{ t.name }}</el-tag>
              </div>
              <div class="tl-excerpt">{{ excerpt(log.content) }}</div>
            </el-card>
          </el-timeline-item>
        </el-timeline>
      </div>

      <div v-if="timelineHasMore" class="load-more">
        <el-button :loading="timelineLoading" @click="loadTimeline(false)">加载更多</el-button>
      </div>
    </div>

    <!-- 新增 / 编辑弹窗 -->
    <el-dialog
      v-model="dialogVisible"
      :title="formMode === 'create' ? '新增日志' : '编辑日志'"
      width="1000px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="70px">
        <el-form-item label="标题" prop="title">
          <el-input v-model="form.title" maxlength="200" show-word-limit placeholder="请输入标题" />
        </el-form-item>

        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="类型" prop="type">
              <el-select v-model="form.type" placeholder="请选择类型" style="width: 100%">
                <el-option v-for="o in TYPE_OPTIONS" :key="o.value" :label="o.label" :value="o.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="状态" prop="status">
              <el-radio-group v-model="form.status">
                <el-radio-button v-for="o in STATUS_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</el-radio-button>
              </el-radio-group>
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="标签">
          <el-select
            v-model="form.tagIds"
            multiple
            filterable
            remote
            :remote-method="searchTags"
            :loading="tagLoading"
            clearable
            placeholder="输入关键字搜索标签"
            style="width: 100%"
          >
            <el-option v-for="t in tagOptions" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>

        <el-form-item label="内容" prop="content">
          <div class="editor">
            <el-input
              v-model="form.content"
              type="textarea"
              :rows="16"
              placeholder="支持 Markdown 语法，右侧实时预览"
              class="editor-input"
            />
            <div class="editor-preview">
              <div class="editor-preview-title">实时预览</div>
              <MarkdownRenderer :content="form.content" />
            </div>
          </div>
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>

    <!-- 详情抽屉 -->
    <el-drawer v-model="detailVisible" :title="detail?.title || '日志详情'" size="55%">
      <div v-loading="detailLoading" class="detail-body">
        <template v-if="detail">
          <div class="detail-meta">
            <el-tag :type="typeTagType(detail.type)">{{ detail.type }}</el-tag>
            <el-tag :type="statusTagType(detail.status)">{{ statusLabel(detail.status) }}</el-tag>
            <el-tag v-for="t in detail.tags" :key="t.id" type="info" class="tag-item">{{ t.name }}</el-tag>
            <span class="detail-time">创建于 {{ formatDateTime(detail.createTime) }}</span>
          </div>
          <MarkdownRenderer :content="detail.content" />
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.log-page {
  padding: 16px;
}
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  flex-wrap: wrap;
  gap: 12px;
}
.filters {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.actions {
  display: flex;
  align-items: center;
  gap: 12px;
}
.table {
  background: #fff;
  border-radius: 6px;
}
.pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
.tag-item {
  margin-right: 6px;
}
.muted {
  color: #c0c4cc;
}

/* 时间线视图 */
.timeline-wrap {
  background: #fff;
  border-radius: 6px;
  padding: 24px 24px 16px;
}
.tl-group {
  margin-bottom: 8px;
}
.tl-empty-hint {
  text-align: center;
  color: #909399;
  font-size: 13px;
  padding: 24px 0 8px;
}
.tl-date {
  font-size: 15px;
  font-weight: 600;
  color: #1f2d3d;
  margin: 8px 0 4px;
}
.tl-card {
  cursor: pointer;
}
.tl-title {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
}
.tl-meta {
  margin: 8px 0;
  display: flex;
  align-items: center;
  gap: 6px;
}
.tl-excerpt {
  font-size: 13px;
  color: #909399;
  line-height: 1.6;
}
.load-more {
  text-align: center;
  margin-top: 16px;
}

/* 编辑弹窗：左输入右预览 */
.editor {
  display: flex;
  gap: 16px;
  width: 100%;
}
.editor-input {
  flex: 1;
}
.editor-preview {
  flex: 1;
  border: 1px solid #ebeef5;
  border-radius: 4px;
  padding: 12px;
  overflow-y: auto;
  max-height: 360px;
  background: #fafbfc;
}
.editor-preview-title {
  font-size: 12px;
  color: #909399;
  margin-bottom: 8px;
}

/* 详情抽屉 */
.detail-body {
  min-height: 200px;
}
.detail-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}
.detail-time {
  font-size: 13px;
  color: #909399;
  margin-left: 8px;
}
</style>
