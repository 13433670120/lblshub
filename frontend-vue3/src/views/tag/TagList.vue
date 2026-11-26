<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { createTag, deleteTag, pageTag, updateTag, type TagQueryParams, type TagSavePayload } from '@/api/tag'
import { formatDateTime } from '@/utils/datetime'
import type { Tag } from '@/types'

// ---------- 列表 + 分页 ----------
const list = ref<Tag[]>([])
const loading = ref(false)
const total = ref(0)
const pageNum = ref(1)
const pageSize = ref(10)
const keyword = ref('')

function buildParams(): TagQueryParams {
  const params: TagQueryParams = { pageNum: pageNum.value, pageSize: pageSize.value }
  if (keyword.value.trim()) params.name = keyword.value.trim()
  return params
}

async function loadList() {
  loading.value = true
  try {
    const res = await pageTag(buildParams())
    list.value = res.records
    total.value = res.total
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    loading.value = false
  }
}

// 搜索 debounce：输入防抖后回到第一页查询
let searchTimer: ReturnType<typeof setTimeout> | null = null
function onSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    pageNum.value = 1
    loadList()
  }, 300)
}

function handlePageChange(p: number) {
  pageNum.value = p
  loadList()
}

function handleSizeChange(s: number) {
  pageSize.value = s
  pageNum.value = 1
  loadList()
}

// ---------- 新增 / 编辑 ----------
const dialogVisible = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const editId = ref<number | null>(null)
const submitting = ref(false)
const formRef = ref<FormInstance>()
const form = reactive({ name: '' })

// 与后端 TagSaveDTO 对齐：标签名必填、≤64，同一用户下唯一（后端兜底）
const formRules: FormRules = {
  name: [
    { required: true, message: '请输入标签名', trigger: 'blur' },
    {
      validator: (_rule, value, callback) => {
        if (value && value.trim() === '') callback(new Error('标签名不能为纯空格'))
        else callback()
      },
      trigger: 'blur'
    },
    { max: 64, message: '标签名长度不能超过 64', trigger: 'blur' }
  ]
}

function openCreate() {
  formMode.value = 'create'
  editId.value = null
  form.name = ''
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

function openEdit(row: Tag) {
  formMode.value = 'edit'
  editId.value = row.id
  form.name = row.name
  dialogVisible.value = true
  formRef.value?.clearValidate()
}

async function submitForm() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    const payload: TagSavePayload = { name: form.name.trim() }
    if (formMode.value === 'create') {
      await createTag(payload)
      ElMessage.success('新增成功')
    } else {
      await updateTag(editId.value!, payload)
      ElMessage.success('修改成功')
    }
    dialogVisible.value = false
    loadList()
  } catch {
    // 错误已由响应拦截器统一提示（如「标签名已存在」）
  } finally {
    submitting.value = false
  }
}

// ---------- 删除 ----------
async function handleDelete(row: Tag) {
  try {
    await ElMessageBox.confirm(`确定删除标签「${row.name}」吗？将同步解除与所有日志的关联。`, '删除确认', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning'
    })
  } catch {
    return
  }
  try {
    await deleteTag(row.id)
    ElMessage.success('删除成功')
    loadList()
  } catch {
    // 错误已由响应拦截器统一提示
  }
}

onMounted(loadList)
</script>

<template>
  <div class="tag-page">
    <div class="toolbar">
      <el-input
        v-model="keyword"
        placeholder="按标签名搜索"
        clearable
        style="width: 240px"
        @input="onSearch"
        @clear="onSearch"
      />
      <el-button type="primary" :icon="Plus" @click="openCreate">新增标签</el-button>
    </div>

    <el-table v-loading="loading" :data="list" stripe empty-text="暂无标签">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="name" label="标签名" min-width="220" />
      <el-table-column label="创建时间" width="180">
        <template #default="{ row }">{{ formatDateTime(row.createTime) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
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

    <el-dialog
      v-model="dialogVisible"
      :title="formMode === 'create' ? '新增标签' : '编辑标签'"
      width="480px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="80px">
        <el-form-item label="标签名" prop="name">
          <el-input
            v-model="form.name"
            maxlength="64"
            show-word-limit
            placeholder="请输入标签名"
            @keyup.enter="submitForm"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.tag-page {
  padding: 16px;
}
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}
.pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
