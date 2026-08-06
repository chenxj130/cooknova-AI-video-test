<template>
  <div>
    <div class="card">
      <h2>🔒 敏感专区（M4 · 🔴 能力）</h2>
      <p class="muted">人物替换 / 虚拟换装 — 必须签署协议 + 申请合规令牌 + 输出永久显式标识</p>

      <el-alert v-if="!signed" type="warning" :closable="false" show-icon style="margin-bottom: 16px">
        未签署协议，所有 🔴 能力将被拒绝。
      </el-alert>
      <el-alert v-else type="success" :closable="false" show-icon style="margin-bottom: 16px">
        已签署协议，可申请合规令牌并调用 🔴 能力。
      </el-alert>

      <el-card v-if="!signed" header="第一步：签署 🔴 能力使用协议">
        <el-form label-width="120px">
          <el-form-item label="本人身份">
            <el-input v-model="agreement.identity" placeholder="您的身份标识（设备 ID / 邮箱）" />
          </el-form-item>
          <el-form-item label="使用场景">
            <el-input v-model="agreement.purpose" type="textarea" :rows="3"
                      placeholder="如：本人素材二次创作 / 自有团队演示..." />
          </el-form-item>
          <el-form-item label="素材来源声明">
            <el-checkbox v-model="agreement.authorized">本人对所上传素材（含人脸、服饰）拥有合法授权，不侵犯第三方肖像权与著作权</el-checkbox>
            <el-checkbox v-model="agreement.no_third_party">承诺不将本平台用于任何第三方侵权用途（含盗搬他人 AI 内容）</el-checkbox>
          </el-form-item>
          <el-form-item label="电子签名">
            <el-input v-model="agreement.signature" placeholder="请输入您的姓名或机构名作为电子签名" />
          </el-form-item>
          <el-button type="primary" :disabled="!canSign" @click="onSign">签署协议</el-button>
        </el-form>
      </el-card>

      <el-card v-else header="第二步：申请合规令牌" style="margin-top: 16px">
        <el-form label-width="100px">
          <el-form-item label="目标能力">
            <el-select v-model="tokenRequest.node_id" style="width: 240px">
              <el-option label="人物替换 (face_swap)" value="face_swap" />
              <el-option label="虚拟换装 (try_on)" value="try_on" />
            </el-select>
          </el-form-item>
          <el-form-item label="使用目的">
            <el-input v-model="tokenRequest.purpose" type="textarea" :rows="2" />
          </el-form-item>
          <el-button type="primary" @click="onRequestToken" :loading="requesting">申请令牌</el-button>
        </el-form>
        <div v-if="token" class="card" style="margin-top: 16px; border-color: #f56c6c">
          <strong style="color: #f56c6c">合规令牌</strong>
          <p class="muted">复制此令牌在调用 🔴 节点时通过 compliance_token 字段传入。每次令牌 30 分钟有效。</p>
          <pre style="background:#fff5f5; padding: 12px; border-radius:6px; word-break: break-all">{{ token }}</pre>
        </div>
      </el-card>

      <el-card v-if="signed" header="第三步：调用 🔴 能力" style="margin-top: 16px">
        <el-tabs v-model="activeTab">
          <el-tab-pane label="人物替换" name="face">
            <el-form label-width="100px">
              <el-form-item label="视频 URL">
                <el-input v-model="faceSwap.video_url" placeholder="https://..." />
              </el-form-item>
              <el-form-item label="目标人脸 ID">
                <el-input v-model="faceSwap.face_ids" placeholder="face_001,face_002" />
              </el-form-item>
              <el-form-item label="令牌">
                <el-input v-model="faceSwap.token" type="textarea" :rows="2" />
              </el-form-item>
              <el-button type="danger" :disabled="!canCallFace" @click="onCallFaceSwap" :loading="calling">执行换脸</el-button>
            </el-form>
            <el-alert v-if="faceResult" type="info" :closable="false" style="margin-top: 12px">
              <pre style="white-space: pre-wrap">{{ faceResult }}</pre>
            </el-alert>
          </el-tab-pane>
          <el-tab-pane label="虚拟换装" name="tryon">
            <el-form label-width="100px">
              <el-form-item label="人物 URL">
                <el-input v-model="tryOn.person_url" placeholder="https://..." />
              </el-form-item>
              <el-form-item label="服饰 ID">
                <el-input v-model="tryOn.garment_ids" placeholder="garment_001" />
              </el-form-item>
              <el-form-item label="令牌">
                <el-input v-model="tryOn.token" type="textarea" :rows="2" />
              </el-form-item>
              <el-button type="danger" :disabled="!canCallTryOn" @click="onCallTryOn" :loading="calling">执行换装</el-button>
            </el-form>
            <el-alert v-if="tryOnResult" type="info" :closable="false" style="margin-top: 12px">
              <pre style="white-space: pre-wrap">{{ tryOnResult }}</pre>
            </el-alert>
          </el-tab-pane>
        </el-tabs>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import { sidecar } from "@/api/sidecar";

const signed = ref(false);
const agreement = reactive({
  identity: "", purpose: "", authorized: false, no_third_party: false, signature: "",
});
const canSign = computed(() =>
  agreement.identity && agreement.purpose && agreement.authorized && agreement.no_third_party && agreement.signature
);
function onSign() {
  signed.value = true;
  ElMessage.success("协议已签署（V0.3 §1.2）");
}

const tokenRequest = reactive({ node_id: "face_swap", purpose: "本人素材二次创作" });
const requesting = ref(false);
const token = ref<string>("");
async function onRequestToken() {
  requesting.value = true;
  try {
    // M4 mock：本地模拟签发（生产对接云后端 /api/compliance/token）
    const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
    const payload = btoa(JSON.stringify({
      sub: agreement.identity, node_id: tokenRequest.node_id,
      scope: "compliance", purpose: tokenRequest.purpose,
      iat: Math.floor(Date.now() / 1000),
      exp: Math.floor(Date.now() / 1000) + 1800,
    }));
    const sig = btoa("mock-signature");
    token.value = `${header}.${payload}.${sig}`;
    ElMessage.success("令牌已签发（30 分钟有效）");
  } finally { requesting.value = false; }
}

const activeTab = ref("face");
const faceSwap = reactive({ video_url: "", face_ids: "face_001", token: "" });
const tryOn = reactive({ person_url: "", garment_ids: "garment_001", token: "" });
const faceResult = ref<any>(null);
const tryOnResult = ref<any>(null);
const calling = ref(false);
const canCallFace = computed(() => faceSwap.video_url && faceSwap.token);
const canCallTryOn = computed(() => tryOn.person_url && tryOn.token);

async function onCallFaceSwap() {
  calling.value = true; faceResult.value = null;
  try {
    const r = await sidecar.submitTask({
      node_id: "face_swap",
      params: {
        video_url: faceSwap.video_url,
        face_ids: faceSwap.face_ids.split(",").map(s => s.trim()),
      },
      route_mode: "relay",
      compliance_token: faceSwap.token,
    });
    let final = null;
    for (let i = 0; i < 30; i++) {
      await new Promise(res => setTimeout(res, 500));
      const cur = await sidecar.getTask(r.task.id);
      if (cur.status === "success" || cur.status === "failed") { final = cur; break; }
    }
    faceResult.value = JSON.stringify(final?.result || final, null, 2);
  } catch (e: any) { ElMessage.error(e.message); }
  finally { calling.value = false; }
}
async function onCallTryOn() {
  calling.value = true; tryOnResult.value = null;
  try {
    const r = await sidecar.submitTask({
      node_id: "try_on",
      params: {
        person_url: tryOn.person_url,
        garment_ids: tryOn.garment_ids.split(",").map(s => s.trim()),
      },
      route_mode: "relay",
      compliance_token: tryOn.token,
    });
    let final = null;
    for (let i = 0; i < 30; i++) {
      await new Promise(res => setTimeout(res, 500));
      const cur = await sidecar.getTask(r.task.id);
      if (cur.status === "success" || cur.status === "failed") { final = cur; break; }
    }
    tryOnResult.value = JSON.stringify(final?.result || final, null, 2);
  } catch (e: any) { ElMessage.error(e.message); }
  finally { calling.value = false; }
}
</script>