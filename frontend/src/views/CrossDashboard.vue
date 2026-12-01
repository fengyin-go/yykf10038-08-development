<template>
  <section class="page cross-dashboard">
    <header class="page-head">
      <div>
        <h2>跨模块联动看板</h2>
        <p class="page-desc">展示各业务模块间的数据联动关系与健康状况</p>
      </div>
    </header>

    <div v-if="loading" class="loading">加载中…</div>
    <div v-else-if="errorMessage" class="error-text">{{ errorMessage }}</div>

    <template v-else>
      <!-- 联动统计卡片 -->
      <div class="stat-row">
        <article class="stat-card">
          <span class="stat-label">关联链路总数</span>
          <strong class="stat-value">{{ dashboard.cross_module_stats.total_cross_links }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">跨模块联动数</span>
          <strong class="stat-value">{{ dashboard.cross_module_stats.modules_with_cross_behavior }}</strong>
        </article>
        <article class="stat-card">
          <span class="stat-label">活跃数据流</span>
          <strong class="stat-value">{{ dashboard.cross_module_stats.active_cross_flows }}</strong>
        </article>
      </div>

      <!-- 路线-观测联动密度 -->
      <section class="cross-section">
        <h3>巡护路线 → 物种观测 联动密度</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>路线名称</th>
              <th>路线状态</th>
              <th>关联观测数</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in dashboard.route_obs_density" :key="item.route_name">
              <td>{{ item.route_name }}</td>
              <td>{{ item.route_status }}</td>
              <td>{{ item.linked_observations }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 观测-评估联动 -->
      <section class="cross-section">
        <h3>物种观测 → 栖息地评估 驱动覆盖率</h3>
        <p>
          栖息地评估总数：{{ dashboard.habitat_coverage.total_habitat_records }}，
          其中观测驱动：{{ dashboard.habitat_coverage.observation_driven }}
          ({{ dashboard.habitat_coverage.driven_ratio }})
        </p>
      </section>

      <!-- 观测-样本联动 -->
      <section class="cross-section">
        <h3>物种观测 → 样本采集 关联率</h3>
        <p>
          观测总数：{{ dashboard.observation_sample_linkage.total_observations }}，
          有样本关联：{{ dashboard.observation_sample_linkage.observations_with_samples }}
          ({{ dashboard.observation_sample_linkage.linkage_rate }})
        </p>
      </section>

      <!-- 疫病-事件触发 -->
      <section class="cross-section" v-if="dashboard.disease_incident_triggers.length">
        <h3>疫病监测 → 突发事件 触发链</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>监测物种</th>
              <th>疫病状态</th>
              <th>触发事件数</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in dashboard.disease_incident_triggers" :key="item.disease_species">
              <td>{{ item.disease_species }}</td>
              <td>{{ item.disease_status }}</td>
              <td>{{ item.triggered_incidents }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 相机产出 -->
      <section class="cross-section">
        <h3>红外相机 → 物种观测 数据产出</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>相机编号</th>
              <th>相机状态</th>
              <th>已产出观测</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in dashboard.camera_production" :key="item.camera_code">
              <td>{{ item.camera_code }}</td>
              <td>{{ item.camera_status }}</td>
              <td>{{ item.has_yielded_observation ? '是' : '否' }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 培训考核 → 装备配备 负重准用联动 -->
      <section class="cross-section" v-if="dashboard.load_qualification_watch?.length">
        <h3>培训考核 → 装备配备 负重准用联动</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>队员编号</th>
              <th>姓名</th>
              <th>当前负重上限(公斤)</th>
              <th>已交付装备</th>
              <th>待交付申请</th>
              <th>复核后需收回</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in dashboard.load_qualification_watch" :key="item.member_id">
              <td>{{ item.member_id }}</td>
              <td>{{ item.member_name }}</td>
              <td>{{ item.current_limit ?? '—' }}</td>
              <td>{{ item.delivered }}</td>
              <td>{{ item.pending_delivery }}</td>
              <td>{{ item.recall_needed }}</td>
            </tr>
          </tbody>
        </table>
      </section>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { loadCrossDashboard } from '@/api/backend-service'

const dashboard = ref<Record<string, any>>({})
const loading = ref(true)
const errorMessage = ref('')

onMounted(async () => {
  try {
    const result = await loadCrossDashboard()
    if (result.ok) {
      dashboard.value = result.dashboard
    } else {
      errorMessage.value = '跨模块看板加载失败'
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '加载失败'
  } finally {
    loading.value = false
  }
})
</script>