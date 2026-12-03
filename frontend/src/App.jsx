import { startTransition, useEffect, useState } from "react"
import { Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom"

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8080"
const TOKEN_KEY = "ead-token"

const LESSON_CARD_TYPES = [
  {
    value: "texto",
    label: "Texto",
    hint: "Bloco rico para instrucoes, resumo da aula ou atividade guiada.",
  },
  {
    value: "imagem",
    label: "Imagem",
    hint: "Envie uma imagem do seu computador ou use uma URL publica para montar galerias, infograficos ou capas.",
  },
  {
    value: "video",
    label: "Video",
    hint: "Envie um video em arquivo ou use um link direto/URL de YouTube ou Vimeo.",
  },
  {
    value: "pdf",
    label: "PDF",
    hint: "Envie o PDF da aula ou mantenha uma URL publica para preview rapido do material.",
  },
  {
    value: "link",
    label: "Link",
    hint: "Encaminhe o aluno para ferramentas externas, formularios ou referencias.",
  },
  {
    value: "embed",
    label: "Embed",
    hint: "Ideal para dashboards, lousas, mapas mentais e outros iframes publicos.",
  },
]

const CARD_TYPE_LABELS = Object.fromEntries(LESSON_CARD_TYPES.map((option) => [option.value, option.label]))

function createEmptyLessonCard(index = 1) {
  return {
    title: `Card ${index}`,
    body: "",
    asset_type: "texto",
    asset_url: "",
    asset_name: "",
    button_label: "",
  }
}

function createEmptyCourseForm() {
  return {
    title: "",
    description: "",
    category: "",
    cohort_name: "",
    start_date: "",
    end_date: "",
    capacity: 200,
    price: 0,
    is_paid: false,
    is_active: true,
  }
}

function toInputDate(value) {
  return value ? String(value).slice(0, 10) : ""
}

function buildCourseFormFromCourse(course) {
  return {
    title: course?.title ?? "",
    description: course?.description ?? "",
    category: course?.category ?? "",
    cohort_name: course?.cohort_name ?? "",
    start_date: toInputDate(course?.start_date),
    end_date: toInputDate(course?.end_date),
    capacity: Number(course?.capacity ?? 200),
    price: Number(course?.price ?? 0),
    is_paid: Boolean(course?.is_paid),
    is_active: course?.is_active ?? true,
  }
}

function getDefaultRoute(user) {
  return user?.role === "admin" ? "/admin" : "/dashboard"
}

function getCardTypeHint(assetType) {
  return LESSON_CARD_TYPES.find((option) => option.value === assetType)?.hint ?? "Configure o card para publicar o conteudo."
}

function toEmbeddableUrl(url) {
  if (!url) return ""

  try {
    const parsed = new URL(url)
    const hostname = parsed.hostname.replace(/^www\./, "")

    if (hostname === "youtu.be") {
      const videoId = parsed.pathname.replace("/", "")
      return videoId ? `https://www.youtube.com/embed/${videoId}` : url
    }

    if (hostname === "youtube.com" || hostname === "m.youtube.com") {
      if (parsed.pathname.startsWith("/embed/")) {
        return url
      }
      const videoId = parsed.searchParams.get("v")
      return videoId ? `https://www.youtube.com/embed/${videoId}` : url
    }

    if (hostname === "vimeo.com") {
      const videoId = parsed.pathname.split("/").filter(Boolean)[0]
      return videoId ? `https://player.vimeo.com/video/${videoId}` : url
    }
  } catch {
    return url
  }

  return url
}

function isDirectVideo(url) {
  return /\.(mp4|webm|ogg|mov)(\?.*)?$/i.test(url ?? "")
}

function normalizeErrorDetail(detail) {
  if (!detail) {
    return "Nao foi possivel concluir a solicitacao."
  }

  if (typeof detail === "string") {
    return detail
  }

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (typeof item === "string") {
          return item
        }

        if (item?.msg && Array.isArray(item.loc)) {
          const field = item.loc.filter((part) => part !== "body").join(" > ")
          return field ? `${field}: ${item.msg}` : item.msg
        }

        if (item?.msg) {
          return item.msg
        }

        return null
      })
      .filter(Boolean)

    return messages.length > 0 ? messages.join(" | ") : "Erro de validacao na requisicao."
  }

  if (typeof detail === "object") {
    if (typeof detail.message === "string") {
      return detail.message
    }

    if (typeof detail.detail === "string") {
      return detail.detail
    }
  }

  return String(detail)
}

async function apiFetch(path, { token, method = "GET", body } = {}) {
  const isFormData = typeof FormData !== "undefined" && body instanceof FormData
  let response
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(body && !isFormData ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? (isFormData ? body : JSON.stringify(body)) : undefined,
    })
  } catch (error) {
    const message =
      error instanceof TypeError
        ? "Falha de comunicacao com a API. Verifique se o gateway e os servicos estao ativos."
        : "Nao foi possivel concluir a solicitacao."
    throw new Error(message)
  }

  if (!response.ok) {
    let detail = "Nao foi possivel concluir a solicitacao."
    try {
      const payload = await response.json()
      detail = normalizeErrorDetail(payload.detail ?? payload.message ?? detail)
    } catch {
      detail = response.statusText || detail
    }
    const error = new Error(detail)
    error.status = response.status
    throw error
  }

  if (response.status === 204) {
    return null
  }

  return response.json()
}

function formatDate(value) {
  if (!value) return "-"
  const dateOnly = String(value).match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (dateOnly) {
    return `${dateOnly[3]}/${dateOnly[2]}/${dateOnly[1]}`
  }
  return new Date(value).toLocaleDateString("pt-BR")
}

function formatDateTime(value) {
  if (!value) return "-"
  return new Date(value).toLocaleString("pt-BR")
}

function formatCurrency(value) {
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
  }).format(Number(value ?? 0))
}

function normalizeDigits(value) {
  return String(value ?? "").replace(/\D/g, "")
}

function detectCardBrand(cardNumber) {
  const digits = normalizeDigits(cardNumber)
  if (digits.startsWith("4")) return "Visa"
  if (/^5[1-5]/.test(digits) || /^2(2[2-9]|[3-6]\d|7[01])/.test(digits)) return "Mastercard"
  if (/^3[47]/.test(digits)) return "Amex"
  if (/^6(?:011|5)/.test(digits)) return "Discover"
  if (/^35/.test(digits)) return "JCB"
  return "Cartao de credito"
}

function sumPaidAmount(payments) {
  return payments
    .filter((item) => item.status === "paid" || item.status === "scheduled")
    .reduce((acc, item) => acc + Number(item.amount ?? 0), 0)
}

function DashboardPage({
  currentUser,
  courses,
  profile,
  enrollments,
  progress,
  payments,
  states,
  onLoadCities,
  notice,
  onNotice,
  onSaveProfile,
}) {
  const [form, setForm] = useState({
    cpf: "",
    name: currentUser?.name ?? "",
    email: currentUser?.email ?? "",
    whatsapp: "",
    telegram: "",
    state_id: "",
    city_id: "",
    city: "",
    state: "",
    education_level: "medio",
  })
  const [cities, setCities] = useState([])
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    setForm({
      cpf: profile?.cpf ?? "",
      name: profile?.name ?? currentUser?.name ?? "",
      email: profile?.email ?? currentUser?.email ?? "",
      whatsapp: profile?.whatsapp ?? "",
      telegram: profile?.telegram ?? "",
      state_id: profile?.state_id ? String(profile.state_id) : "",
      city_id: profile?.city_id ? String(profile.city_id) : "",
      city: profile?.city ?? "",
      state: profile?.state_code ?? profile?.state ?? "",
      education_level: profile?.education_level ?? "medio",
    })
  }, [profile, currentUser])

  useEffect(() => {
    let cancelled = false
    async function fetchCities() {
      if (!form.state || !onLoadCities) {
        setCities([])
        return
      }
      try {
        const list = await onLoadCities(form.state)
        if (!cancelled) {
          setCities(list)
        }
      } catch {
        if (!cancelled) {
          setCities([])
        }
      }
    }
    fetchCities()
    return () => {
      cancelled = true
    }
  }, [form.state, onLoadCities])

  const averageProgress =
    progress.length > 0
      ? Math.round(progress.reduce((acc, item) => acc + item.percentage, 0) / progress.length)
      : 0
  const paidLessons = payments.filter((item) => item.status === "paid" || item.status === "scheduled").length
  const totalSpent = sumPaidAmount(payments)

  if (currentUser?.role === "admin") {
    return (
      <div className="page-enter space-y-8">
        <section className="grid gap-5 lg:grid-cols-[1.35fr,0.65fr]">
          <div className="glass-panel overflow-hidden p-8">
            <div className="mb-6 inline-flex rounded-full border border-white/10 bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.35em] text-surf">
              visao admin
            </div>
            <h1 className="max-w-3xl font-serif text-4xl text-white sm:text-5xl">
              Seu cockpit administrativo agora separa cadastro, curriculo e experiencia do aluno.
            </h1>
            <p className="mt-4 max-w-2xl text-sm leading-7 text-slate-300">
              Use o Studio Admin para cadastrar cursos e desenhar aulas em cards. O restante da plataforma fica livre para catalogo, progresso e consumo do conteudo final.
            </p>
            <NavLink className="soft-button-primary mt-6 w-full sm:w-auto" to="/admin">
              Abrir Studio Admin
            </NavLink>
          </div>

          <div className="grid gap-4">
            <StatCard label="Cursos publicados" value={courses.length} accent="from-surf to-cyan-400" />
            <StatCard label="Pagamentos do seu usuario" value={paidLessons} accent="from-mango to-coral" />
            <StatCard label="Acesso administrativo" value="ativo" accent="from-emerald-400 to-lime-300" />
          </div>
        </section>

        <section className="glass-panel p-6">
          <div className="flex items-center justify-between gap-4">
            <div>
              <h2 className="text-2xl font-semibold text-white">Cursos mais recentes</h2>
              <p className="mt-1 text-sm text-slate-300">Confira rapidamente as turmas ja disponiveis antes de editar aulas no Studio Admin.</p>
            </div>
            <NavLink className="soft-button-muted" to="/courses">
              Ver catalogo
            </NavLink>
          </div>
          <div className="mt-5 grid gap-4 xl:grid-cols-2">
            {courses.length === 0 ? (
              <EmptyState title="Nenhum curso publicado" text="Crie o primeiro curso para liberar a aba de aulas no Studio Admin." />
            ) : (
              [...courses]
                .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
                .slice(0, 4)
                .map((course) => (
                  <article key={course.id} className="rounded-3xl border border-white/10 bg-slate-950/35 p-5">
                    <div className="flex items-center justify-between gap-3">
                      <h3 className="text-lg font-semibold text-white">{course.title}</h3>
                      <span className="rounded-full bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.25em] text-slate-300">
                        {course.cohort_name}
                      </span>
                    </div>
                    <p className="mt-3 text-sm leading-6 text-slate-300">{course.description}</p>
                    <dl className="mt-4 space-y-2 text-sm text-slate-200">
                      <InfoRow label="Inicio" value={formatDate(course.start_date)} />
                      <InfoRow label="Janela" value={`${formatDate(course.enrollment_window_open)} ate ${formatDate(course.enrollment_window_close)}`} />
                    </dl>
                  </article>
                ))
            )}
          </div>
        </section>
      </div>
    )
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    try {
      await onSaveProfile(form)
      onNotice({ type: "success", text: "Perfil salvo com sucesso." })
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="page-enter space-y-8">
      <section className="grid gap-5 lg:grid-cols-[1.5fr,1fr]">
        <div className="glass-panel overflow-hidden p-8">
          <div className="mb-6 inline-flex rounded-full border border-white/10 bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.35em] text-surf">
            painel principal
          </div>
          <h1 className="max-w-2xl font-serif text-4xl text-white sm:text-5xl">
            {currentUser?.name}, sua operacao EAD esta concentrada em um unico cockpit.
          </h1>
          <p className="mt-4 max-w-2xl text-sm text-slate-300">
            Complete o perfil, acompanhe matriculas, veja a vigencia do acesso e monitore o ritmo de estudos de cada curso.
          </p>
          {notice ? (
            <div
              className={`mt-6 rounded-2xl border px-4 py-3 text-sm ${
                notice.type === "success"
                  ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-100"
                  : "border-coral/40 bg-coral/10 text-rose-100"
              }`}
            >
              {notice.text}
            </div>
          ) : null}
        </div>

        <div className="grid gap-4">
          <StatCard label="Cursos ativos" value={enrollments.length} accent="from-surf to-cyan-400" />
          <StatCard label="Media de progresso" value={`${averageProgress}%`} accent="from-mango to-coral" />
          <StatCard label="Aulas pagas" value={paidLessons} accent="from-emerald-400 to-lime-300" />
          <StatCard
            label="Total investido"
            value={formatCurrency(totalSpent)}
            accent="from-fuchsia-400 to-sky-400"
          />
        </div>
      </section>

      <section className="grid gap-5 xl:grid-cols-[1.2fr,0.8fr]">
        <form className="glass-panel p-6" onSubmit={handleSubmit}>
          <div className="mb-5">
            <h2 className="text-2xl font-semibold text-white">Perfil do aluno</h2>
            <p className="mt-1 text-sm text-slate-300">
              O CPF e obrigatorio para matricula. Os demais dados alimentam o relacionamento e a comunicacao.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <FieldInput label="CPF (11 dígitos)" inputMode="numeric" maxLength={14} value={form.cpf} onChange={(value) => setForm((prev) => ({ ...prev, cpf: value }))} />
            <FieldInput label="Nome" value={form.name} onChange={(value) => setForm((prev) => ({ ...prev, name: value }))} />
            <FieldInput label="Email" type="email" value={form.email} onChange={(value) => setForm((prev) => ({ ...prev, email: value }))} />
            <FieldInput
              label="WhatsApp"
              value={form.whatsapp}
              onChange={(value) => setForm((prev) => ({ ...prev, whatsapp: value }))}
            />
            <FieldInput
              label="Telegram"
              value={form.telegram}
              onChange={(value) => setForm((prev) => ({ ...prev, telegram: value }))}
            />
            <div>
              <label className="mb-2 block text-sm font-medium text-slate-200">Estado (UF normalizada)</label>
              <select
                className="soft-input"
                onChange={(event) => {
                  const selectedCode = event.target.value
                  const matchedState = states.find((item) => item.code === selectedCode)
                  setForm((prev) => ({
                    ...prev,
                    state: selectedCode,
                    state_id: matchedState ? String(matchedState.id) : "",
                    city: "",
                    city_id: "",
                  }))
                }}
                required
                value={form.state}
              >
                <option value="">Selecione a UF</option>
                {states.map((st) => (
                  <option key={st.id} value={st.code}>
                    {st.code} - {st.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-2 block text-sm font-medium text-slate-200">Cidade</label>
              <input
                className="soft-input"
                list="normalized-cities-list"
                onChange={(event) => {
                  const val = event.target.value
                  const matchedCity = cities.find((c) => c.name.toLowerCase() === val.trim().toLowerCase())
                  setForm((prev) => ({
                    ...prev,
                    city: val,
                    city_id: matchedCity ? String(matchedCity.id) : "",
                  }))
                }}
                placeholder={form.state ? "Escolha ou digite a cidade" : "Selecione primeiro o estado"}
                required
                value={form.city}
              />
              <datalist id="normalized-cities-list">
                {cities.map((c) => (
                  <option key={c.id} value={c.name} />
                ))}
              </datalist>
            </div>
            <div>
              <label className="mb-2 block text-sm font-medium text-slate-200">Escolaridade</label>
              <select
                className="soft-input"
                onChange={(event) => setForm((prev) => ({ ...prev, education_level: event.target.value }))}
                value={form.education_level}
              >
                <option value="medio">Ensino medio</option>
                <option value="superior">Ensino superior</option>
                <option value="pos-graduacao">Pos-graduacao</option>
              </select>
            </div>
          </div>
          <button className="soft-button-primary mt-6 w-full" disabled={saving} type="submit">
            {saving ? "Salvando..." : profile?.id ? "Atualizar perfil" : "Criar perfil"}
          </button>
        </form>

        <div className="space-y-5">
          <div className="glass-panel p-6">
            <div className="flex items-center justify-between gap-4">
              <div>
                <h2 className="text-2xl font-semibold text-white">Persistencia do cadastro</h2>
                <p className="mt-1 text-sm text-slate-300">
                  Seu perfil fica ativo por 6 meses apos a ultima atividade relevante na plataforma.
                </p>
              </div>
              <span
                className={`rounded-full px-3 py-1 text-xs uppercase tracking-[0.25em] ${
                  profile?.persistence_status === "expired"
                    ? "bg-coral/15 text-coral"
                    : "bg-emerald-400/15 text-emerald-200"
                }`}
              >
                {profile?.persistence_status === "expired" ? "expirado" : "ativo"}
              </span>
            </div>
            {profile ? (
              <dl className="mt-5 space-y-2 text-sm text-slate-200">
                <InfoRow label="Politica" value={`${profile.persistence_policy_months ?? 6} meses apos a ultima atividade`} />
                <InfoRow label="Mantido ate" value={formatDate(profile.persistence_expires_at)} />
                <InfoRow
                  label="Ultima atividade"
                  value={
                    profile.last_activity_at
                      ? `${formatDateTime(profile.last_activity_at)} - ${profile.last_activity_source ?? "atividade"}`
                      : "-"
                  }
                />
              </dl>
            ) : (
              <p className="mt-5 text-sm leading-6 text-slate-300">
                Assim que voce criar o perfil de aluno, a politica de persistencia passa a ser rastreada automaticamente.
              </p>
            )}
          </div>

          <div className="glass-panel p-6">
          <h2 className="text-2xl font-semibold text-white">Seus cursos</h2>
          <div className="mt-5 space-y-4">
            {enrollments.length === 0 ? (
              <EmptyState
                title="Nenhuma matricula ainda"
                text="Assim que voce se matricular em um curso, ele aparece aqui com prazo final e grupo."
              />
            ) : (
              enrollments.map((enrollment) => {
                const courseProgress = progress.find((item) => item.course_id === enrollment.course_id)
                return (
                  <article key={enrollment.id} className="rounded-3xl border border-white/10 bg-slate-900/60 p-4">
                    <div className="flex items-center justify-between gap-4">
                      <div>
                        <h3 className="text-lg font-semibold text-white">{enrollment.course_title}</h3>
                        <p className="text-sm text-slate-300">
                          Grupo {enrollment.group_number} - prazo final {formatDate(enrollment.final_delivery_deadline)}
                        </p>
                      </div>
                      <span className="rounded-full bg-surf/[0.15] px-3 py-1 text-xs font-semibold uppercase tracking-[0.25em] text-surf">
                        {courseProgress?.percentage ?? 0}%
                      </span>
                    </div>
                  </article>
                )
              })
            )}
          </div>
        </div>
        </div>
      </section>
    </div>
  )
}

function CoursesPage({
  currentUser,
  profile,
  courses,
  enrollments,
  onEnroll,
  notice,
}) {
  const activeCourses = courses.filter((course) => course.is_active)
  const paidCourses = courses.filter((course) => course.is_paid)

  return (
    <div className="page-enter space-y-6">
      <section className="grid gap-5 lg:grid-cols-[1.4fr,0.8fr]">
        <div className="glass-panel overflow-hidden p-8">
          <div className="mb-6 inline-flex rounded-full border border-white/10 bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.35em] text-surf">
            catalogo
          </div>
          <h1 className="max-w-3xl font-serif text-4xl text-white sm:text-5xl">
            Cursos organizados por turma, janela de matricula e valor.
          </h1>
          <p className="mt-4 max-w-2xl text-sm leading-7 text-slate-300">
            Aqui fica a vitrine da operacao EAD. Cursos pagos agora cobram no cartao aula por aula, conforme o aluno conclui a trilha.
          </p>
          {currentUser?.role === "admin" ? (
            <div className="mt-6 rounded-3xl border border-surf/25 bg-surf/[0.08] p-5">
              <p className="text-sm leading-6 text-slate-200">
                O fluxo administrativo foi separado do catalogo publico. Use o Studio Admin para cadastrar cursos, escolher a turma e desenhar as aulas em cards de PDF, video, imagem, link ou embed.
              </p>
              <NavLink className="soft-button-primary mt-4 w-full sm:w-auto" to="/admin">
                Abrir Studio Admin
              </NavLink>
            </div>
          ) : null}
        </div>

        <div className="grid gap-4">
          <StatCard label="Cursos ativos" value={activeCourses.length} accent="from-surf to-cyan-400" />
          <StatCard label="Cursos pagos" value={paidCourses.length} accent="from-mango to-coral" />
          <StatCard label="Suas matriculas" value={enrollments.length} accent="from-emerald-400 to-lime-300" />
        </div>
      </section>

      {notice ? (
        <div
          className={`rounded-2xl border px-4 py-3 text-sm ${
            notice.type === "success"
              ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-100"
              : "border-coral/40 bg-coral/10 text-rose-100"
          }`}
        >
          {notice.text}
        </div>
      ) : null}

      <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
        {courses.map((course) => {
          const enrollment = enrollments.find((item) => item.course_id === course.id)
          return (
            <article key={course.id} className="glass-panel flex flex-col p-6">
              <div className="mb-4 flex items-center justify-between gap-3">
                <span className="rounded-full bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.28em] text-slate-200">
                  {course.category || "trilha"}
                </span>
                <span className="rounded-full bg-mango/[0.15] px-3 py-1 text-xs font-semibold uppercase tracking-[0.25em] text-mango">
                  {course.is_paid ? `${formatCurrency(course.price)} por aula` : "gratuito"}
                </span>
              </div>
              <h2 className="text-2xl font-semibold text-white">{course.title}</h2>
              <p className="mt-3 flex-1 text-sm leading-6 text-slate-300">{course.description}</p>
              <dl className="mt-5 space-y-2 text-sm text-slate-200">
                <InfoRow label="Turma" value={course.cohort_name} />
                <InfoRow label="Inicio" value={formatDate(course.start_date)} />
                <InfoRow label="Janela" value={`${formatDate(course.enrollment_window_open)} ate ${formatDate(course.enrollment_window_close)}`} />
                <InfoRow label="Capacidade" value={`${course.capacity} alunos`} />
              </dl>
              {enrollment ? (
                <button className="soft-button-muted mt-6 w-full" disabled type="button">
                  Matriculado no grupo {enrollment.group_number}
                </button>
              ) : currentUser?.role === "admin" ? (
                <button className="soft-button-muted mt-6 w-full" disabled type="button">
                  Matriculas de admin sao feitas via conta de aluno
                </button>
              ) : (
                <button
                  className="soft-button-primary mt-6 w-full"
                  onClick={() => onEnroll(course)}
                  type="button"
                >
                  Matricular agora
                </button>
              )}
              {course.is_paid ? (
                <p className="mt-3 text-xs leading-5 text-slate-300">O cartao de credito sera cobrado apenas nas aulas pagas que voce concluir.</p>
              ) : null}
              {!profile?.cpf && currentUser?.role !== "admin" ? (
                <p className="mt-3 text-xs text-coral">Complete seu perfil com CPF no dashboard antes de se matricular.</p>
              ) : null}
            </article>
          )
        })}
      </section>
    </div>
  )
}

function LessonsPage({
  currentUser,
  courses,
  enrollments,
  progress,
  lessons,
  payments,
  selectedCourseId,
  onSelectCourse,
  onCompleteLesson,
  onLoadExam,
  onLoadExamStatus,
  onSubmitExamAttempt,
  onNotice,
  notice,
}) {
  const visibleCourses =
    currentUser?.role === "admin"
      ? courses
      : courses.filter((course) => enrollments.some((item) => item.course_id === course.id))
  const selectedCourse = visibleCourses.find((course) => String(course.id) === String(selectedCourseId))
  const activeProgress = progress.find((item) => item.course_id === Number(selectedCourseId))
  const completedCount = activeProgress?.completed_lessons ?? 0
  const availableLessons = activeProgress?.available_lessons ?? 0
  const [paymentModalLesson, setPaymentModalLesson] = useState(null)
  const [processingLessonId, setProcessingLessonId] = useState(null)
  const [examModalLesson, setExamModalLesson] = useState(null)
  const [examData, setExamData] = useState(null)
  const [examStatusMap, setExamStatusMap] = useState({})
  const [examAnswers, setExamAnswers] = useState({})
  const [examResult, setExamResult] = useState(null)
  const [examLoading, setExamLoading] = useState(false)
  const [examSubmitting, setExamSubmitting] = useState(false)
  const [paymentForm, setPaymentForm] = useState({
    card_holder_name: currentUser?.name ?? "",
    card_number: "",
    expiry_month: "",
    expiry_year: "",
    cvv: "",
    billing_mode: "weekly_debit",
  })

  useEffect(() => {
    setPaymentModalLesson(null)
    setExamModalLesson(null)
    setExamData(null)
    setExamResult(null)
    setExamAnswers({})
    setPaymentForm({
      card_holder_name: currentUser?.name ?? "",
      card_number: "",
      expiry_month: "",
      expiry_year: "",
      cvv: "",
      billing_mode: "weekly_debit",
    })
  }, [currentUser?.name, selectedCourseId])

  useEffect(() => {
    let cancelled = false
    async function loadStatuses() {
      if (!onLoadExamStatus || !currentUser?.id) return
      const examLessons = lessons.filter((item) => item.has_exam)
      if (examLessons.length === 0) {
        setExamStatusMap({})
        return
      }
      const entries = await Promise.all(
        examLessons.map(async (item) => {
          try {
            const st = await onLoadExamStatus(item.id, String(currentUser.id))
            return [item.id, st]
          } catch {
            return [item.id, null]
          }
        }),
      )
      if (!cancelled) {
        setExamStatusMap(Object.fromEntries(entries))
      }
    }
    loadStatuses()
    return () => {
      cancelled = true
    }
  }, [lessons, currentUser?.id, onLoadExamStatus])

  const paymentBrand = detectCardBrand(paymentForm.card_number)

  function openPaymentModal(lesson) {
    setPaymentModalLesson(lesson)
    setPaymentForm({
      card_holder_name: currentUser?.name ?? "",
      card_number: "",
      expiry_month: "",
      expiry_year: "",
      cvv: "",
      billing_mode: "weekly_debit",
    })
  }

  function closePaymentModal() {
    setPaymentModalLesson(null)
  }

  async function openExamModal(lesson) {
    setExamModalLesson(lesson)
    setExamData(null)
    setExamResult(null)
    setExamAnswers({})
    setExamLoading(true)
    try {
      const data = await onLoadExam(lesson.id)
      setExamData(data)
    } catch (error) {
      onNotice({ type: "error", text: error.message })
      setExamModalLesson(null)
    } finally {
      setExamLoading(false)
    }
  }

  function closeExamModal() {
    setExamModalLesson(null)
    setExamData(null)
    setExamResult(null)
    setExamAnswers({})
  }

  async function handleExamSubmit(event) {
    event.preventDefault()
    if (!examModalLesson || !examData) return
    const total = examData.questions?.length ?? 30
    if (Object.keys(examAnswers).length < total) {
      onNotice({ type: "error", text: `Responda todas as ${total} questoes antes de enviar a prova ENADE.` })
      return
    }
    setExamSubmitting(true)
    try {
      const result = await onSubmitExamAttempt(examModalLesson.id, examAnswers)
      setExamResult(result)
      if (onLoadExamStatus && currentUser?.id) {
        const updatedStatus = await onLoadExamStatus(examModalLesson.id, String(currentUser.id))
        setExamStatusMap((prev) => ({ ...prev, [examModalLesson.id]: updatedStatus }))
      }
      onNotice({
        type: result.passed ? "success" : "error",
        text: result.passed
          ? `Aprovado na prova ENADE com ${result.score}% (${result.correct_count}/30).`
          : `Nota ${result.score}% abaixo do minimo (${result.passing_score}%). Tentativas restantes: ${result.attempts_remaining}.`,
      })
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setExamSubmitting(false)
    }
  }

  async function submitLessonCompletion(lesson, paymentPayload) {
    setProcessingLessonId(lesson.id)
    try {
      await onCompleteLesson(Number(selectedCourseId), lesson.id, paymentPayload ? { payment: paymentPayload } : undefined)
      if (paymentPayload) {
        closePaymentModal()
      }
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setProcessingLessonId(null)
    }
  }

  async function handleLessonAction(lesson, paymentRecord) {
    if (lesson.has_exam && !examStatusMap[lesson.id]?.passed) {
      await openExamModal(lesson)
      return
    }
    if (Number(lesson.price ?? 0) > 0 && !paymentRecord) {
      openPaymentModal(lesson)
      return
    }

    await submitLessonCompletion(lesson)
  }

  async function handlePaymentSubmit(event) {
    event.preventDefault()
    if (!paymentModalLesson) return

    await submitLessonCompletion(paymentModalLesson, {
      card_holder_name: paymentForm.card_holder_name.trim(),
      card_number: paymentForm.card_number.trim(),
      expiry_month: Number(paymentForm.expiry_month),
      expiry_year: Number(paymentForm.expiry_year),
      cvv: paymentForm.cvv.trim(),
      billing_mode: paymentForm.billing_mode,
    })
  }

  return (
    <div className="page-enter space-y-6">
      <section className="grid gap-5 lg:grid-cols-[1.25fr,0.75fr]">
        <div className="glass-panel p-8">
          <div className="mb-6 inline-flex rounded-full border border-white/10 bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.35em] text-surf">
            jornada
          </div>
          <h1 className="max-w-3xl font-serif text-4xl text-white sm:text-5xl">
            Aulas em cards com liberacao semanal e ordem protegida.
          </h1>
          <p className="mt-4 max-w-2xl text-sm leading-7 text-slate-300">
            Cada aula pode combinar texto, imagem, video, PDF, links externos ou embeds. Quando a trilha for paga, a cobranca acontece no cartao aula por aula, no momento da conclusao.
          </p>
          {currentUser?.role === "admin" ? (
            <div className="mt-6 rounded-3xl border border-mango/30 bg-mango/[0.08] p-5">
              <p className="text-sm leading-6 text-slate-200">
                A criacao de cursos e aulas agora acontece no Studio Admin. Esta tela ficou focada na visualizacao da experiencia final e no acompanhamento da liberacao dos cards.
              </p>
              <NavLink className="soft-button-primary mt-4 w-full sm:w-auto" to="/admin">
                Montar aulas no Studio Admin
              </NavLink>
            </div>
          ) : null}
        </div>

        <div className="glass-panel space-y-5 p-6">
          <div>
            <h2 className="text-xl font-semibold text-white">Curso em foco</h2>
            <p className="mt-1 text-sm text-slate-300">
              Escolha a trilha para ver a sequencia, os cards liberados e o proximo passo do aluno.
            </p>
          </div>
          <div>
            <label className="mb-2 block text-sm font-medium text-slate-200">Curso</label>
            <select
              className="soft-input"
              onChange={(event) => onSelectCourse(event.target.value)}
              value={selectedCourseId ?? ""}
            >
              <option value="">Selecione um curso</option>
              {visibleCourses.map((course) => (
                <option key={course.id} value={course.id}>
                  {course.title}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <MiniPill
              title="Aulas liberadas"
              text={selectedCourseId ? `${availableLessons} disponiveis para esta trilha.` : "Selecione um curso para calcular a janela."}
            />
            <MiniPill
              title="Concluidas"
              text={selectedCourseId ? `${completedCount} registradas no progresso atual.` : "O progresso aparece assim que o curso for escolhido."}
            />
          </div>
        </div>
      </section>

      {notice ? (
        <div
          className={`rounded-2xl border px-4 py-3 text-sm ${
            notice.type === "success"
              ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-100"
              : "border-coral/40 bg-coral/10 text-rose-100"
          }`}
        >
          {notice.text}
        </div>
      ) : null}

      {!selectedCourseId ? <EmptyState title="Selecione um curso" text="Escolha uma trilha para abrir a grade de aulas e visualizar seus cards." /> : null}

      {selectedCourseId && lessons.length === 0 ? (
        <EmptyState title="Nenhuma aula cadastrada" text="Esse curso ainda nao recebeu aulas. Assim que o admin publicar, os cards aparecem aqui." />
      ) : null}

      {selectedCourse ? (
        <div className="glass-panel flex flex-col gap-5 p-6 xl:flex-row xl:items-center xl:justify-between">
          <div>
            <p className="text-xs uppercase tracking-[0.35em] text-slate-400">curriculo</p>
            <h2 className="mt-2 text-2xl font-semibold text-white">{selectedCourse.title}</h2>
            <p className="mt-2 max-w-3xl text-sm leading-7 text-slate-300">{selectedCourse.description}</p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:w-[420px]">
            <MiniPill title="Turma" text={selectedCourse.cohort_name} />
            <MiniPill title="Cards publicados" text={`${lessons.reduce((acc, lesson) => acc + (lesson.cards?.length ?? 0), 0)} blocos nesta trilha.`} />
          </div>
        </div>
      ) : null}

      <div className="grid gap-5">
        {lessons.map((lesson) => {
          const completed = completedCount >= lesson.order_index
          const unlocked =
            currentUser?.role === "admin" || (availableLessons >= lesson.release_week && lesson.order_index <= completedCount + 1)
          const canComplete = currentUser?.role !== "admin" && unlocked && !completed
          const lessonPrice = Number(lesson.price ?? 0)
          const paymentRecord = payments.find(
            (item) => item.lesson_id === lesson.id && (item.status === "paid" || item.status === "scheduled"),
          )
          const examStatus = examStatusMap[lesson.id]
          const isProcessing = processingLessonId === lesson.id

          return (
            <article key={lesson.id} className="glass-panel overflow-hidden p-6">
              <div className="flex flex-col gap-5 xl:flex-row xl:items-start xl:justify-between">
                <div>
                  <div className="mb-3 flex flex-wrap items-center gap-3">
                    <span className="rounded-full bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.25em] text-slate-200">
                      semana {lesson.release_week}
                    </span>
                    <span className="rounded-full bg-surf/[0.15] px-3 py-1 text-xs uppercase tracking-[0.25em] text-surf">
                      {lesson.type} - {lesson.duration_minutes} min
                    </span>
                    <span className="rounded-full bg-mango/[0.15] px-3 py-1 text-xs uppercase tracking-[0.25em] text-mango">
                      {lessonPrice > 0 ? `${formatCurrency(lessonPrice)} no cartao` : "sem cobranca"}
                    </span>
                    <span className="rounded-full bg-white/[0.06] px-3 py-1 text-xs uppercase tracking-[0.25em] text-slate-300">
                      {lesson.cards?.length ?? 0} cards
                    </span>
                    {lesson.has_exam ? (
                      <span className="rounded-full bg-fuchsia-500/20 px-3 py-1 text-xs uppercase tracking-[0.25em] text-fuchsia-200">
                        prova ENADE (30 questoes)
                      </span>
                    ) : null}
                  </div>
                  <h2 className="text-2xl font-semibold text-white">
                    {lesson.order_index}. {lesson.title}
                  </h2>
                  <p className="mt-3 max-w-3xl text-sm leading-7 text-slate-300">{lesson.description}</p>
                </div>
                <div className="flex min-w-[220px] flex-col items-start gap-3 xl:items-end">
                  <span
                    className={`rounded-full px-3 py-1 text-xs font-semibold uppercase tracking-[0.25em] ${
                      completed
                        ? "bg-emerald-500/[0.15] text-emerald-100"
                        : unlocked
                          ? "bg-mango/[0.15] text-mango"
                          : "bg-white/[0.08] text-slate-300"
                    }`}
                  >
                    {completed ? "concluida" : unlocked ? "disponivel" : "bloqueada"}
                  </span>
                  {paymentRecord ? (
                    <span
                      className={`rounded-full px-3 py-1 text-xs font-semibold uppercase tracking-[0.25em] ${
                        paymentRecord.status === "scheduled"
                          ? "bg-amber-400/20 text-amber-200"
                          : "bg-emerald-500/[0.15] text-emerald-100"
                      }`}
                    >
                      {paymentRecord.status === "scheduled"
                        ? `debito semanal agendado (${formatDate(paymentRecord.scheduled_debit_at)})`
                        : `pago no ${paymentRecord.card_brand || "cartao"} final ${paymentRecord.card_last_four || "****"}`}
                    </span>
                  ) : null}
                  {lesson.has_exam && unlocked ? (
                    <button className="soft-button-muted" onClick={() => openExamModal(lesson)} type="button">
                      {examStatus?.passed
                        ? `ENADE aprovado (${examStatus.best_score}%)`
                        : "Realizar Prova ENADE (30 questoes)"}
                    </button>
                  ) : null}
                  {canComplete ? (
                    <button className="soft-button-primary" disabled={isProcessing} onClick={() => handleLessonAction(lesson, paymentRecord)} type="button">
                      {isProcessing
                        ? "Processando..."
                        : lesson.has_exam && !examStatus?.passed
                          ? "Fazer Prova ENADE primeiro"
                          : lessonPrice > 0 && !paymentRecord
                            ? `Autorizar ${formatCurrency(lessonPrice)} e concluir`
                            : "Marcar como concluida"}
                    </button>
                  ) : null}
                  {lessonPrice > 0 && !completed ? (
                    <p className="text-right text-xs leading-5 text-slate-300">
                      {paymentRecord
                        ? "Pagamento desta aula ja aprovado. Agora basta concluir o conteudo."
                        : "Esta aula gera cobranca unica no cartao quando for concluida."}
                    </p>
                  ) : null}
                  {!unlocked && currentUser?.role !== "admin" ? (
                    <p className="text-right text-xs leading-5 text-slate-400">
                      Esta aula abre quando a semana {lesson.release_week} estiver liberada e as anteriores forem concluidas.
                    </p>
                  ) : null}
                </div>
              </div>

              {unlocked ? (
                <div className="mt-6 grid gap-4 xl:grid-cols-2">
                  {(lesson.cards?.length ? lesson.cards : [{ title: "Conteudo", body: lesson.content, asset_type: "texto" }]).map((card, index) => (
                    <LessonCardDisplay
                      key={`${lesson.id}-${index}-${card.title}`}
                      card={{
                        title: card.title || `Card ${index + 1}`,
                        body: card.body ?? "",
                        asset_type: card.asset_type ?? "texto",
                        asset_url: card.asset_url ?? "",
                        button_label: card.button_label ?? "",
                      }}
                    />
                  ))}
                </div>
              ) : (
                <div className="mt-6 rounded-3xl border border-white/10 bg-slate-950/35 p-5">
                  <p className="text-sm leading-6 text-slate-300">
                    Esta aula esta protegida pela sequencia semanal. Quando chegar a vez dela, os cards aparecem aqui automaticamente.
                  </p>
                </div>
              )}
            </article>
          )
        })}
      </div>

      {paymentModalLesson ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 px-4 py-8 backdrop-blur-sm">
          <form className="glass-panel w-full max-w-2xl space-y-5 p-6" onSubmit={handlePaymentSubmit}>
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-mango">cartao de credito</p>
                <h2 className="mt-2 text-2xl font-semibold text-white">Concluir aula com cobranca</h2>
                <p className="mt-2 text-sm leading-6 text-slate-300">
                  {paymentModalLesson.title} sera cobrada por {formatCurrency(paymentModalLesson.price)} no cartao de credito.
                </p>
              </div>
              <button className="soft-button-muted" onClick={closePaymentModal} type="button">
                Fechar
              </button>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <FieldInput
                label="Nome no cartao"
                onChange={(value) => setPaymentForm((prev) => ({ ...prev, card_holder_name: value }))}
                required
                value={paymentForm.card_holder_name}
              />
              <FieldInput
                label="Numero do cartao"
                inputMode="numeric"
                onChange={(value) => setPaymentForm((prev) => ({ ...prev, card_number: value }))}
                required
                value={paymentForm.card_number}
              />
              <FieldInput
                label="Mes de validade"
                max={12}
                min={1}
                onChange={(value) => setPaymentForm((prev) => ({ ...prev, expiry_month: value }))}
                required
                type="number"
                value={paymentForm.expiry_month}
              />
              <FieldInput
                label="Ano de validade"
                min={new Date().getFullYear()}
                onChange={(value) => setPaymentForm((prev) => ({ ...prev, expiry_year: value }))}
                required
                type="number"
                value={paymentForm.expiry_year}
              />
              <FieldInput
                label="CVV"
                inputMode="numeric"
                maxLength={4}
                onChange={(value) => setPaymentForm((prev) => ({ ...prev, cvv: value }))}
                required
                value={paymentForm.cvv}
              />
              <div>
                <label className="mb-2 block text-sm font-medium text-slate-200">Modalidade de cobranca</label>
                <select
                  className="soft-input"
                  onChange={(event) => setPaymentForm((prev) => ({ ...prev, billing_mode: event.target.value }))}
                  value={paymentForm.billing_mode}
                >
                  <option value="weekly_debit">Debito no final da semana (RN-37)</option>
                  <option value="immediate">Liquidacao imediata no cartao</option>
                </select>
              </div>
              <div className="rounded-2xl border border-white/10 bg-slate-950/35 px-4 py-3 text-sm text-slate-200 md:col-span-2">
                <div className="flex flex-wrap justify-between gap-4">
                  <div>
                    <p className="font-medium text-white">Bandeira identificada</p>
                    <p className="mt-1 text-slate-300">{paymentBrand}</p>
                  </div>
                  <div>
                    <p className="font-medium text-white">Valor desta aula</p>
                    <p className="mt-1 text-mango">{formatCurrency(paymentModalLesson.price)}</p>
                  </div>
                </div>
                <p className="mt-2 text-xs text-slate-400">
                  Numero completo e CVV nao sao persistidos (RN-36). No modo semanal, a captura financeira ocorre no fechamento de domingo.
                </p>
              </div>
            </div>

            <button className="soft-button-primary w-full" disabled={processingLessonId === paymentModalLesson.id} type="submit">
              {processingLessonId === paymentModalLesson.id
                ? "Autorizando cartao e concluindo..."
                : paymentForm.billing_mode === "weekly_debit"
                  ? `Agendar debito semanal (${formatCurrency(paymentModalLesson.price)}) e concluir`
                  : `Pagar ${formatCurrency(paymentModalLesson.price)} e concluir aula`}
            </button>
          </form>
        </div>
      ) : null}

      {examModalLesson ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/90 px-4 py-6 backdrop-blur-sm">
          <div className="glass-panel flex max-h-[90vh] w-full max-w-4xl flex-col overflow-hidden p-6">
            <div className="flex items-start justify-between gap-4 border-b border-white/10 pb-4">
              <div>
                <p className="text-xs uppercase tracking-[0.35em] text-fuchsia-300">avaliacao padrao enade - 30 questoes</p>
                <h2 className="mt-2 text-2xl font-semibold text-white">{examData?.title || examModalLesson.title}</h2>
                <p className="mt-1 text-sm text-slate-300">
                  {examData?.instructions || "Responda todas as 30 questoes objetivas (A a E)."}
                </p>
              </div>
              <button className="soft-button-muted" onClick={closeExamModal} type="button">
                Fechar
              </button>
            </div>

            <div className="mt-4 flex-1 overflow-y-auto pr-2">
              {examLoading ? (
                <div className="py-12 text-center text-slate-300">Carregando prova ENADE...</div>
              ) : examResult ? (
                <div className="space-y-4">
                  <div
                    className={`rounded-3xl border p-5 ${
                      examResult.passed
                        ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-100"
                        : "border-coral/40 bg-coral/10 text-rose-100"
                    }`}
                  >
                    <h3 className="text-xl font-semibold">
                      {examResult.passed ? "Aprovado na Avaliacao ENADE" : "Nota insuficiente"}
                    </h3>
                    <p className="mt-2 text-sm">
                      Acertos: {examResult.correct_count}/{examResult.total_questions} ({examResult.score}%) - Nota minima: {examResult.passing_score}% - Tentativa {examResult.attempt_number} (restantes: {examResult.attempts_remaining}).
                    </p>
                  </div>
                  <div className="grid gap-3 md:grid-cols-2">
                    {examResult.review?.map((item) => (
                      <div key={item.question_number} className="rounded-2xl border border-white/10 bg-slate-950/45 p-4 text-xs">
                        <p className="font-semibold text-white">
                          Questao {String(item.question_number).padStart(2, "0")} -{" "}
                          <span className={item.is_correct ? "text-emerald-300" : "text-coral"}>
                            {item.is_correct ? "Correta" : "Incorreta"}
                          </span>
                        </p>
                        <p className="mt-1 text-slate-300">
                          Marcada: {item.selected_option} | Gabarito: {item.correct_option}
                        </p>
                        {item.explanation ? <p className="mt-1 text-slate-400">{item.explanation}</p> : null}
                      </div>
                    ))}
                  </div>
                </div>
              ) : examData ? (
                <form className="space-y-5" id="enade-exam-form" onSubmit={handleExamSubmit}>
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-slate-950/40 px-4 py-3 text-xs text-slate-300">
                    <span>Respondidas: {Object.keys(examAnswers).length} / {examData.questions?.length ?? 30}</span>
                    <span>Nota minima: {examData.passing_score}% | Max. tentativas: {examData.max_attempts}</span>
                  </div>
                  {examData.questions?.map((q) => (
                    <article key={q.question_number} className="rounded-3xl border border-white/10 bg-slate-950/40 p-5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs uppercase tracking-[0.25em] text-surf">
                          Questao {String(q.question_number).padStart(2, "0")}
                        </span>
                        <span className="rounded-full bg-white/[0.08] px-3 py-1 text-[11px] uppercase tracking-[0.2em] text-slate-300">
                          {q.competency_area === "formacao_geral" ? "Formacao Geral" : "Componente Especifico"}
                        </span>
                      </div>
                      {q.context_text ? <p className="mt-3 text-xs leading-6 text-slate-400">{q.context_text}</p> : null}
                      <p className="mt-2 text-sm font-medium text-white">{q.statement}</p>
                      <div className="mt-3 space-y-2">
                        {["A", "B", "C", "D", "E"].map((opt) => (
                          <label
                            key={opt}
                            className={`flex cursor-pointer items-start gap-3 rounded-2xl border px-4 py-2.5 text-sm transition ${
                              examAnswers[String(q.question_number)] === opt
                                ? "border-surf/60 bg-surf/15 text-white"
                                : "border-white/10 bg-slate-950/35 text-slate-300 hover:bg-white/[0.06]"
                            }`}
                          >
                            <input
                              checked={examAnswers[String(q.question_number)] === opt}
                              className="mt-1 accent-cyan-400"
                              name={`enade-q-${q.question_number}`}
                              onChange={() =>
                                setExamAnswers((prev) => ({ ...prev, [String(q.question_number)]: opt }))
                              }
                              type="radio"
                              value={opt}
                            />
                            <span>
                              <strong className="mr-2 text-white">{opt})</strong>
                              {q.options?.[opt]}
                            </span>
                          </label>
                        ))}
                      </div>
                    </article>
                  ))}
                </form>
              ) : null}
            </div>

            {examData && !examResult && currentUser?.role !== "admin" ? (
              <div className="mt-4 border-t border-white/10 pt-4">
                <button className="soft-button-primary w-full" disabled={examSubmitting} form="enade-exam-form" type="submit">
                  {examSubmitting ? "Corrigindo 30 questoes..." : "Enviar Prova ENADE"}
                </button>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  )
}

function AdminStudioPage({
  courses,
  lessons,
  notice,
  onCreateCourse,
  onCreateLesson,
  onDeleteCourse,
  onGenerateEnadeTemplate,
  onLoadWeeklySettlements,
  onRunWeeklySettlement,
  onNotice,
  onSelectCourse,
  onUpdateCourse,
  onUploadLessonAsset,
  selectedCourseId,
}) {
  const [activeTab, setActiveTab] = useState("courses")
  const [editingCourseId, setEditingCourseId] = useState(null)
  const [creatingCourse, setCreatingCourse] = useState(false)
  const [creatingLesson, setCreatingLesson] = useState(false)
  const [deletingCourseId, setDeletingCourseId] = useState("")
  const [uploadingCardIndex, setUploadingCardIndex] = useState(null)
  const [generatingExamLessonId, setGeneratingExamLessonId] = useState(null)
  const [settlementsData, setSettlementsData] = useState(null)
  const [settlementsLoading, setSettlementsLoading] = useState(false)
  const [runningSettlement, setRunningSettlement] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function loadSettlements() {
      if (activeTab !== "settlements" || !onLoadWeeklySettlements) return
      setSettlementsLoading(true)
      try {
        const data = await onLoadWeeklySettlements()
        if (!cancelled) setSettlementsData(data)
      } catch (error) {
        if (!cancelled) onNotice({ type: "error", text: error.message })
      } finally {
        if (!cancelled) setSettlementsLoading(false)
      }
    }
    loadSettlements()
    return () => {
      cancelled = true
    }
  }, [activeTab, onLoadWeeklySettlements])

  async function handleGenerateEnade(lesson) {
    setGeneratingExamLessonId(lesson.id)
    try {
      await onGenerateEnadeTemplate(lesson.id)
      onNotice({ type: "success", text: `Prova ENADE (30 questoes) gerada para "${lesson.title}".` })
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setGeneratingExamLessonId(null)
    }
  }

  async function handleExecuteSettlement(forceAll = false) {
    setRunningSettlement(true)
    try {
      const batch = await onRunWeeklySettlement({ force_all: forceAll })
      const refreshed = await onLoadWeeklySettlements()
      setSettlementsData(refreshed)
      onNotice({
        type: "success",
        text: `Lote #${batch.batch_id} liquidado: ${batch.total_payments} cobranca(s) totalizando ${formatCurrency(batch.total_amount)}.`,
      })
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setRunningSettlement(false)
    }
  }
  const [courseForm, setCourseForm] = useState(() => createEmptyCourseForm())
  const [lessonForm, setLessonForm] = useState({
    course_id: selectedCourseId ?? "",
    title: "",
    description: "",
    type: "video",
    order_index: "",
    price: 0,
    cards: [createEmptyLessonCard()],
  })

  const selectedCourse = courses.find((course) => String(course.id) === String(selectedCourseId))

  useEffect(() => {
    setLessonForm((prev) => ({
      ...prev,
      course_id: selectedCourseId ?? "",
      price:
        String(prev.course_id) === String(selectedCourseId)
          ? prev.price
          : selectedCourse?.is_paid
            ? Number(selectedCourse.price ?? 0)
            : 0,
    }))
  }, [selectedCourse, selectedCourseId])

  useEffect(() => {
    if (editingCourseId && !courses.some((course) => String(course.id) === String(editingCourseId))) {
      setEditingCourseId(null)
      setCourseForm(createEmptyCourseForm())
    }
  }, [courses, editingCourseId])

  function resetCourseEditor() {
    setEditingCourseId(null)
    setCourseForm(createEmptyCourseForm())
  }

  function startEditingCourse(course) {
    setEditingCourseId(String(course.id))
    setCourseForm(buildCourseFormFromCourse(course))
    setActiveTab("courses")
    onSelectCourse(String(course.id))
  }

  function updateLessonCard(cardIndex, patch) {
    setLessonForm((prev) => ({
      ...prev,
      cards: prev.cards.map((card, index) => {
        if (index !== cardIndex) return card
        const nextCard = { ...card, ...patch }
        if (patch.asset_type === "texto") {
          nextCard.asset_url = ""
          nextCard.asset_name = ""
          nextCard.button_label = ""
        }
        return nextCard
      }),
    }))
  }

  function addLessonCard() {
    setLessonForm((prev) => ({
      ...prev,
      cards: [...prev.cards, createEmptyLessonCard(prev.cards.length + 1)],
    }))
  }

  function removeLessonCard(cardIndex) {
    setLessonForm((prev) => ({
      ...prev,
      cards: prev.cards.filter((_, index) => index !== cardIndex),
    }))
  }

  async function handleCourseSubmit(event) {
    event.preventDefault()
    setCreatingCourse(true)
    try {
      if (editingCourseId) {
        const updatedCourse = await onUpdateCourse(editingCourseId, courseForm)
        onNotice({ type: "success", text: "Curso atualizado com sucesso." })
        setCourseForm(buildCourseFormFromCourse(updatedCourse))
        onSelectCourse(String(updatedCourse.id))
      } else {
        const createdCourse = await onCreateCourse(courseForm)
        onNotice({ type: "success", text: "Curso cadastrado com sucesso no Studio Admin." })
        setCourseForm(createEmptyCourseForm())
        setActiveTab("lessons")
        onSelectCourse(String(createdCourse.id))
      }
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setCreatingCourse(false)
    }
  }

  async function handleDeleteCourse(course) {
    const confirmDelete = window.confirm(`Deseja remover o curso "${course.title}" do catalogo?`)
    if (!confirmDelete) return

    setDeletingCourseId(String(course.id))
    try {
      await onDeleteCourse(course.id)
      if (String(editingCourseId) === String(course.id)) {
        resetCourseEditor()
      }
      onNotice({ type: "success", text: "Curso removido do catalogo com sucesso." })
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setDeletingCourseId("")
    }
  }

  async function handleAssetUpload(cardIndex, file) {
    if (!file) return

    setUploadingCardIndex(cardIndex)
    try {
      const asset = await onUploadLessonAsset(file, lessonForm.cards[cardIndex]?.asset_type)
      updateLessonCard(cardIndex, {
        asset_type: asset.asset_type,
        asset_url: asset.asset_url,
        asset_name: asset.filename,
      })
      onNotice({ type: "success", text: `${asset.filename} enviado com sucesso.` })
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setUploadingCardIndex(null)
    }
  }

  async function handleLessonSubmit(event) {
    event.preventDefault()
    setCreatingLesson(true)
    try {
      const normalizedCards = lessonForm.cards.map((card, index) => ({
        title: card.title.trim() || `Card ${index + 1}`,
        body: card.body.trim() || "",
        asset_type: card.asset_type,
        asset_url: card.asset_url.trim() || "",
        button_label: card.button_label.trim() || "",
      }))
      const firstTextCard = normalizedCards.find((card) => card.asset_type === "texto" && card.body)

      await onCreateLesson({
        course_id: Number(lessonForm.course_id),
        title: lessonForm.title.trim(),
        description: lessonForm.description.trim(),
        type: lessonForm.type,
        order_index: lessonForm.order_index ? Number(lessonForm.order_index) : undefined,
        price: Number(lessonForm.price),
        content: firstTextCard?.body,
        cards: normalizedCards,
      })
      onNotice({ type: "success", text: "Aula publicada com cards multimidia." })
      setLessonForm((prev) => ({
        ...prev,
        title: "",
        description: "",
        order_index: "",
        price: selectedCourse?.is_paid ? Number(selectedCourse.price ?? 0) : 0,
        cards: [createEmptyLessonCard()],
      }))
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    } finally {
      setCreatingLesson(false)
    }
  }

  return (
    <div className="page-enter space-y-6">
      <section className="grid gap-5 xl:grid-cols-[1.2fr,0.8fr]">
        <div className="glass-panel overflow-hidden p-8">
          <div className="mb-6 inline-flex rounded-full border border-white/10 bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.35em] text-surf">
            studio admin
          </div>
          <h1 className="max-w-3xl font-serif text-4xl text-white sm:text-5xl">
            Cadastre cursos, ajuste o catalogo e monte aulas em cards sem misturar operacao com experiencia do aluno.
          </h1>
          <p className="mt-4 max-w-3xl text-sm leading-7 text-slate-300">
            O painel administrativo agora concentra o CRUD completo de cursos, upload real de arquivos para as aulas e a montagem de trilhas em cards prontos para PDF, video, imagem, link ou embed.
          </p>
          <div className="mt-8 grid gap-4 sm:grid-cols-3">
            <MiniPill title="CRUD completo" text="Crie, edite ou remova cursos do catalogo sem perder historico." />
            <MiniPill title="Upload real" text="PDF, imagem e video podem ser enviados direto para os cards." />
            <MiniPill title="Preview rapido" text="O que voce publica aqui aparece na trilha do aluno." />
          </div>
        </div>

        <div className="grid gap-4">
          <StatCard label="Cursos publicados" value={courses.length} accent="from-surf to-cyan-400" />
          <StatCard
            label="Aulas do curso em foco"
            value={selectedCourseId ? lessons.length : 0}
            accent="from-mango to-coral"
          />
          <StatCard
            label="Cards do curso em foco"
            value={selectedCourseId ? lessons.reduce((acc, lesson) => acc + (lesson.cards?.length ?? 0), 0) : 0}
            accent="from-emerald-400 to-lime-300"
          />
        </div>
      </section>

      <div className="glass-panel flex flex-col gap-4 p-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap gap-3">
          {[
            ["courses", "Cursos"],
            ["lessons", "Aulas"],
            ["settlements", "Financeiro / Debito Semanal"],
          ].map(([key, label]) => (
            <button
              key={key}
              className={activeTab === key ? "soft-button-primary min-w-[140px]" : "soft-button-muted min-w-[140px]"}
              onClick={() => setActiveTab(key)}
              type="button"
            >
              {label}
            </button>
          ))}
          {activeTab === "courses" ? (
            <button className="soft-button-muted min-w-[140px]" onClick={resetCourseEditor} type="button">
              Novo curso
            </button>
          ) : null}
        </div>
        <div className="w-full max-w-sm">
          <label className="mb-2 block text-sm font-medium text-slate-200">Curso em foco</label>
          <select className="soft-input" onChange={(event) => onSelectCourse(event.target.value)} value={selectedCourseId ?? ""}>
            <option value="">Selecione um curso</option>
            {courses.map((course) => (
              <option key={course.id} value={course.id}>
                {course.title}
              </option>
            ))}
          </select>
        </div>
      </div>

      {notice ? (
        <div
          className={`rounded-2xl border px-4 py-3 text-sm ${
            notice.type === "success"
              ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-100"
              : "border-coral/40 bg-coral/10 text-rose-100"
          }`}
        >
          {notice.text}
        </div>
      ) : null}

      {activeTab === "courses" ? (
        <section className="grid gap-6 xl:grid-cols-[1.08fr,0.92fr]">
          <form className="glass-panel grid gap-4 p-6 lg:grid-cols-2" onSubmit={handleCourseSubmit}>
            <div className="flex items-start justify-between gap-4 lg:col-span-2">
              <div>
                <h2 className="text-2xl font-semibold text-white">
                  {editingCourseId ? "Editar curso" : "Cadastrar curso"}
                </h2>
                <p className="mt-1 text-sm text-slate-300">
                  Defina turma, datas, capacidade maxima de 200 alunos, disponibilidade e o valor base por aula para trilhas pagas.
                </p>
              </div>
              {editingCourseId ? (
                <button className="soft-button-muted" onClick={resetCourseEditor} type="button">
                  Cancelar edicao
                </button>
              ) : null}
            </div>
            <FieldInput
              label="Titulo"
              required
              value={courseForm.title}
              onChange={(value) => setCourseForm((prev) => ({ ...prev, title: value }))}
            />
            <FieldInput
              label="Categoria"
              value={courseForm.category}
              onChange={(value) => setCourseForm((prev) => ({ ...prev, category: value }))}
            />
            <FieldInput
              label="Turma"
              required
              value={courseForm.cohort_name}
              onChange={(value) => setCourseForm((prev) => ({ ...prev, cohort_name: value }))}
            />
            <FieldInput
              label="Capacidade"
              min={1}
              max={200}
              required
              type="number"
              value={courseForm.capacity}
              onChange={(value) => setCourseForm((prev) => ({ ...prev, capacity: Number(value) }))}
            />
            <FieldInput
              label="Inicio"
              required
              type="date"
              value={courseForm.start_date}
              onChange={(value) => setCourseForm((prev) => ({ ...prev, start_date: value }))}
            />
            <FieldInput
              label="Fim"
              required
              type="date"
              value={courseForm.end_date}
              onChange={(value) => setCourseForm((prev) => ({ ...prev, end_date: value }))}
            />
            <div className="lg:col-span-2">
              <label className="mb-2 block text-sm font-medium text-slate-200">Descricao</label>
              <textarea
                className="soft-input min-h-28"
                required
                value={courseForm.description}
                onChange={(event) => setCourseForm((prev) => ({ ...prev, description: event.target.value }))}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-[1fr,auto,auto] lg:col-span-2">
              <FieldInput
                label="Valor base por aula"
                min={0}
                step="0.01"
                type="number"
                value={courseForm.price}
                onChange={(value) => setCourseForm((prev) => ({ ...prev, price: Number(value), is_paid: Number(value) > 0 }))}
              />
              <label className="flex items-end gap-3 rounded-2xl border border-white/10 bg-slate-950/40 px-4 py-3 text-sm text-slate-200">
                <input
                  checked={courseForm.is_paid}
                  className="mt-1 h-4 w-4 accent-amber-400"
                  onChange={(event) => setCourseForm((prev) => ({ ...prev, is_paid: event.target.checked }))}
                  type="checkbox"
                />
                Curso pago
              </label>
              <label className="flex items-end gap-3 rounded-2xl border border-white/10 bg-slate-950/40 px-4 py-3 text-sm text-slate-200">
                <input
                  checked={courseForm.is_active}
                  className="mt-1 h-4 w-4 accent-emerald-400"
                  onChange={(event) => setCourseForm((prev) => ({ ...prev, is_active: event.target.checked }))}
                  type="checkbox"
                />
                Curso ativo
              </label>
            </div>
            <div className="lg:col-span-2">
              <button className="soft-button-primary w-full" disabled={creatingCourse} type="submit">
                {creatingCourse
                  ? editingCourseId
                    ? "Salvando alteracoes..."
                    : "Publicando curso..."
                  : editingCourseId
                    ? "Salvar alteracoes"
                    : "Cadastrar curso"}
              </button>
            </div>
          </form>

          <div className="glass-panel p-6">
            <div className="flex items-center justify-between gap-4">
              <div>
                <h2 className="text-2xl font-semibold text-white">Cursos cadastrados</h2>
                <p className="mt-1 text-sm text-slate-300">
                  Selecione um curso para focar nas aulas, editar o catalogo ou remover a turma publicada.
                </p>
              </div>
              <span className="rounded-full bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.25em] text-slate-200">
                {courses.length} cursos
              </span>
            </div>
            <div className="mt-5 space-y-4">
              {courses.length === 0 ? (
                <EmptyState title="Nenhum curso cadastrado" text="Comece criando a primeira turma para destravar a aba de aulas." />
              ) : (
                courses.map((course) => (
                  <article
                    key={course.id}
                    className={`rounded-3xl border p-5 transition ${
                      String(course.id) === String(selectedCourseId)
                        ? "border-surf/50 bg-surf/[0.08]"
                        : "border-white/10 bg-slate-950/35"
                    }`}
                  >
                    <button className="w-full text-left" onClick={() => onSelectCourse(String(course.id))} type="button">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <h3 className="text-lg font-semibold text-white">{course.title}</h3>
                        <div className="flex flex-wrap gap-2">
                          <span className="rounded-full bg-mango/[0.15] px-3 py-1 text-xs uppercase tracking-[0.25em] text-mango">
                            {course.is_paid ? `${formatCurrency(course.price)} por aula` : "gratuito"}
                          </span>
                          <span
                            className={`rounded-full px-3 py-1 text-xs uppercase tracking-[0.25em] ${
                              course.is_active ? "bg-emerald-400/15 text-emerald-200" : "bg-white/10 text-slate-300"
                            }`}
                          >
                            {course.is_active ? "ativo" : "inativo"}
                          </span>
                        </div>
                      </div>
                      <p className="mt-3 text-sm leading-6 text-slate-300">{course.description}</p>
                      <dl className="mt-4 space-y-2 text-sm text-slate-200">
                        <InfoRow label="Turma" value={course.cohort_name} />
                        <InfoRow label="Inicio" value={formatDate(course.start_date)} />
                        <InfoRow label="Janela" value={`${formatDate(course.enrollment_window_open)} ate ${formatDate(course.enrollment_window_close)}`} />
                        <InfoRow label="Capacidade" value={`${course.capacity} alunos`} />
                      </dl>
                    </button>
                    <div className="mt-4 flex flex-wrap gap-3">
                      <button className="soft-button-muted" onClick={() => startEditingCourse(course)} type="button">
                        Editar
                      </button>
                      <button
                        className="rounded-2xl border border-coral/30 bg-coral/10 px-4 py-3 text-sm font-semibold text-rose-100 transition hover:bg-coral/20 disabled:cursor-not-allowed disabled:opacity-60"
                        disabled={deletingCourseId === String(course.id)}
                        onClick={() => handleDeleteCourse(course)}
                        type="button"
                      >
                        {deletingCourseId === String(course.id) ? "Removendo..." : "Remover do catalogo"}
                      </button>
                    </div>
                  </article>
                ))
              )}
            </div>
          </div>
        </section>
      ) : activeTab === "settlements" ? (
        <section className="space-y-6">
          <div className="grid gap-4 md:grid-cols-3">
            <StatCard
              label="Cobrancas agendadas"
              value={settlementsData?.pending_count ?? 0}
              accent="from-mango to-coral"
            />
            <StatCard
              label="Total pendente na semana"
              value={formatCurrency(settlementsData?.pending_amount ?? 0)}
              accent="from-surf to-cyan-400"
            />
            <StatCard
              label="Provedor ativo"
              value={settlementsData?.gateway_provider ?? "mock"}
              accent="from-emerald-400 to-lime-300"
            />
          </div>

          <div className="glass-panel flex flex-col gap-4 p-6 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 className="text-2xl font-semibold text-white">Fechamento de Debito Semanal (RF-12 / RN-37)</h2>
              <p className="mt-1 text-sm text-slate-300">
                Proximo fechamento previsto: {formatDateTime(settlementsData?.next_settlement_at)}. Execute o lote para liquidar as cobrancas pre-autorizadas da semana.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                className="soft-button-primary"
                disabled={runningSettlement}
                onClick={() => handleExecuteSettlement(false)}
                type="button"
              >
                {runningSettlement ? "Liquidando..." : "Executar Liquidacao Semanal"}
              </button>
              <button
                className="soft-button-muted"
                disabled={runningSettlement}
                onClick={() => handleExecuteSettlement(true)}
                type="button"
              >
                Forcar liquidacao total
              </button>
            </div>
          </div>

          {settlementsLoading ? (
            <div className="glass-panel p-8 text-center text-slate-300">Carregando lotes semanais...</div>
          ) : (
            <div className="grid gap-6 xl:grid-cols-2">
              <div className="glass-panel p-6">
                <h3 className="text-xl font-semibold text-white">Pagamentos agendados para debito</h3>
                <div className="mt-4 space-y-3">
                  {(settlementsData?.pending_payments ?? []).length === 0 ? (
                    <EmptyState title="Nenhuma cobranca pendente" text="Todas as aulas pagas desta semana ja foram liquidadas." />
                  ) : (
                    settlementsData.pending_payments.map((p) => (
                      <article key={p.id} className="rounded-2xl border border-white/10 bg-slate-950/40 p-4 text-sm">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-white">{p.lesson_title || `Aula #${p.lesson_id}`}</span>
                          <span className="text-mango">{formatCurrency(p.amount)}</span>
                        </div>
                        <p className="mt-1 text-xs text-slate-300">
                          {p.course_title} - Aluno #{p.user_id} - {p.card_brand} final {p.card_last_four}
                        </p>
                        <p className="mt-1 text-xs text-slate-400">
                          Agendado para: {formatDateTime(p.scheduled_debit_at)}
                        </p>
                      </article>
                    ))
                  )}
                </div>
              </div>

              <div className="glass-panel p-6">
                <h3 className="text-xl font-semibold text-white">Historico de lotes liquidados</h3>
                <div className="mt-4 space-y-3">
                  {(settlementsData?.batches ?? []).length === 0 ? (
                    <EmptyState title="Nenhum lote processado" text="Os lotes financeiros semanais executados aparecerao aqui." />
                  ) : (
                    settlementsData.batches.map((b) => (
                      <article key={b.id} className="rounded-2xl border border-white/10 bg-slate-950/40 p-4 text-sm">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-white">Lote #{b.id} ({b.gateway_provider})</span>
                          <span className="text-emerald-300">{formatCurrency(b.total_amount)}</span>
                        </div>
                        <p className="mt-1 text-xs text-slate-300">
                          Semana {formatDate(b.week_start)} a {formatDate(b.week_end)} - {b.total_payments} pagamento(s)
                        </p>
                        <p className="mt-1 text-xs text-slate-400">Processado em {formatDateTime(b.processed_at)}</p>
                      </article>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </section>
      ) : (
        <section className="grid gap-6 xl:grid-cols-[1.05fr,0.95fr]">
          <form className="glass-panel space-y-5 p-6" onSubmit={handleLessonSubmit}>
            <div>
              <h2 className="text-2xl font-semibold text-white">Criar aula em cards</h2>
              <p className="mt-1 text-sm text-slate-300">
                Monte a aula como uma sequencia de blocos. Defina tambem se a conclusao da aula gera cobranca no cartao ou se ela sera gratuita.
              </p>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="md:col-span-2">
                <label className="mb-2 block text-sm font-medium text-slate-200">Curso</label>
                <select
                  className="soft-input"
                  onChange={(event) => onSelectCourse(event.target.value)}
                  required
                  value={lessonForm.course_id}
                >
                  <option value="">Selecione um curso</option>
                  {courses.map((course) => (
                    <option key={course.id} value={course.id}>
                      {course.title}
                    </option>
                  ))}
                </select>
              </div>
              <FieldInput
                label="Titulo"
                required
                value={lessonForm.title}
                onChange={(value) => setLessonForm((prev) => ({ ...prev, title: value }))}
              />
              <FieldInput
                label="Ordem (1 a 40)"
                max={40}
                min={1}
                type="number"
                value={lessonForm.order_index}
                onChange={(value) => setLessonForm((prev) => ({ ...prev, order_index: value }))}
              />
              <FieldInput
                label="Preco da aula"
                min={0}
                step="0.01"
                type="number"
                value={lessonForm.price}
                onChange={(value) => setLessonForm((prev) => ({ ...prev, price: Number(value) }))}
              />
              <div>
                <label className="mb-2 block text-sm font-medium text-slate-200">Tipo</label>
                <select
                  className="soft-input"
                  onChange={(event) => setLessonForm((prev) => ({ ...prev, type: event.target.value }))}
                  value={lessonForm.type}
                >
                  <option value="video">Video</option>
                  <option value="texto">Texto</option>
                  <option value="atividade">Atividade</option>
                </select>
              </div>
              <div className="rounded-2xl border border-white/10 bg-slate-950/35 px-4 py-3 text-sm text-slate-200">
                <p className="font-medium text-white">Regra aplicada automaticamente</p>
                <p className="mt-1 leading-6 text-slate-300">
                  A release semanal segue a ordem da aula, dentro do limite de 40 aulas por curso. Se o preco for maior que zero, a cobranca acontece no cartao ao concluir esta etapa.
                </p>
              </div>
              <div className="md:col-span-2">
                <label className="mb-2 block text-sm font-medium text-slate-200">Descricao</label>
                <textarea
                  className="soft-input min-h-24"
                  required
                  value={lessonForm.description}
                  onChange={(event) => setLessonForm((prev) => ({ ...prev, description: event.target.value }))}
                />
              </div>
            </div>

            <div className="rounded-3xl border border-white/10 bg-slate-950/30 p-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h3 className="text-lg font-semibold text-white">Cards da aula</h3>
                  <p className="mt-1 text-sm text-slate-300">
                    Combine quantos blocos precisar para contar a historia da aula. Cards de imagem, video e PDF aceitam upload real de arquivo.
                  </p>
                </div>
                <button className="soft-button-muted" onClick={addLessonCard} type="button">
                  Adicionar card
                </button>
              </div>
              <div className="mt-4 space-y-4">
                {lessonForm.cards.map((card, index) => (
                  <LessonCardEditor
                    key={`editor-${index}`}
                    card={card}
                    canRemove={lessonForm.cards.length > 1}
                    index={index}
                    onChange={updateLessonCard}
                    onRemove={removeLessonCard}
                    onUploadAsset={handleAssetUpload}
                    uploading={uploadingCardIndex === index}
                  />
                ))}
              </div>
            </div>

            <button className="soft-button-primary w-full" disabled={creatingLesson} type="submit">
              {creatingLesson ? "Publicando aula..." : "Publicar aula"}
            </button>
          </form>

          <div className="space-y-6">
            <div className="glass-panel p-6">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <h2 className="text-2xl font-semibold text-white">Curriculo em foco</h2>
                  <p className="mt-1 text-sm text-slate-300">
                    {selectedCourse ? `Cards publicados para ${selectedCourse.title}.` : "Selecione um curso para ver as aulas existentes."}
                  </p>
                </div>
                {selectedCourse ? (
                  <span className="rounded-full bg-white/[0.08] px-3 py-1 text-xs uppercase tracking-[0.25em] text-slate-200">
                    {lessons.length} aulas
                  </span>
                ) : null}
              </div>
              <div className="mt-5 space-y-4">
                {!selectedCourse ? (
                  <EmptyState title="Selecione um curso" text="Escolha a turma acima para iniciar a criacao de aulas e acompanhar o curriculo." />
                ) : lessons.length === 0 ? (
                  <EmptyState title="Sem aulas publicadas" text="A primeira aula desta turma pode ser montada agora com cards multimidia." />
                ) : (
                  lessons.map((lesson) => (
                    <article key={lesson.id} className="rounded-3xl border border-white/10 bg-slate-950/35 p-5">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <p className="text-xs uppercase tracking-[0.3em] text-slate-400">
                            semana {lesson.release_week} - ordem {lesson.order_index}
                          </p>
                          <h3 className="mt-2 text-lg font-semibold text-white">{lesson.title}</h3>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <span className="rounded-full bg-mango/[0.15] px-3 py-1 text-xs uppercase tracking-[0.25em] text-mango">
                            {Number(lesson.price ?? 0) > 0 ? `${formatCurrency(lesson.price)} no cartao` : "sem cobranca"}
                          </span>
                          <span className="rounded-full bg-surf/[0.15] px-3 py-1 text-xs uppercase tracking-[0.25em] text-surf">
                            {lesson.cards?.length ?? 0} cards
                          </span>
                          {lesson.has_exam ? (
                            <span className="rounded-full bg-fuchsia-500/20 px-3 py-1 text-xs uppercase tracking-[0.25em] text-fuchsia-200">
                              ENADE 30q ativa
                            </span>
                          ) : null}
                        </div>
                      </div>
                      <p className="mt-3 text-sm leading-6 text-slate-300">{lesson.description}</p>
                      {lesson.type === "atividade" ? (
                        <div className="mt-3">
                          <button
                            className="soft-button-muted"
                            disabled={generatingExamLessonId === lesson.id}
                            onClick={() => handleGenerateEnade(lesson)}
                            type="button"
                          >
                            {generatingExamLessonId === lesson.id
                              ? "Gerando 30 questoes..."
                              : lesson.has_exam
                                ? "Recriar Prova ENADE (30 questoes)"
                                : "Gerar Prova ENADE (30 questoes)"}
                          </button>
                        </div>
                      ) : null}
                      <div className="mt-4 grid gap-3">
                        {(lesson.cards ?? []).map((card, index) => (
                          <LessonCardDisplay
                            key={`${lesson.id}-preview-${index}`}
                            card={{
                              title: card.title || `Card ${index + 1}`,
                              body: card.body ?? "",
                              asset_type: card.asset_type ?? "texto",
                              asset_url: card.asset_url ?? "",
                              button_label: card.button_label ?? "",
                            }}
                            compact
                          />
                        ))}
                      </div>
                    </article>
                  ))
                )}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  )
}

function LessonCardEditor({ card, canRemove, index, onChange, onRemove, onUploadAsset, uploading }) {
  const isUploadable = ["imagem", "video", "pdf"].includes(card.asset_type)
  const acceptedFiles =
    card.asset_type === "imagem"
      ? ".png,.jpg,.jpeg,.webp,.gif,image/*"
      : card.asset_type === "video"
        ? ".mp4,.webm,.ogg,.mov,video/*"
        : ".pdf,application/pdf"

  return (
    <article className="rounded-3xl border border-white/10 bg-slate-950/45 p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.3em] text-slate-400">card {index + 1}</p>
          <h4 className="mt-1 text-lg font-semibold text-white">{card.title || `Card ${index + 1}`}</h4>
        </div>
        <button className="soft-button-muted" disabled={!canRemove} onClick={() => onRemove(index)} type="button">
          Remover
        </button>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <FieldInput label="Titulo do card" value={card.title} onChange={(value) => onChange(index, { title: value })} />
        <div>
          <label className="mb-2 block text-sm font-medium text-slate-200">Tipo de recurso</label>
          <select
            className="soft-input"
            onChange={(event) => onChange(index, { asset_type: event.target.value })}
            value={card.asset_type}
          >
            {LESSON_CARD_TYPES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <div className="md:col-span-2">
          <label className="mb-2 block text-sm font-medium text-slate-200">
            {card.asset_type === "texto" ? "Conteudo do card" : "Texto de apoio ou contexto"}
          </label>
          <textarea
            className="soft-input min-h-24"
            onChange={(event) => onChange(index, { body: event.target.value })}
            value={card.body}
          />
        </div>
        {card.asset_type !== "texto" ? (
          <>
            {isUploadable ? (
              <div className="rounded-2xl border border-dashed border-surf/25 bg-surf/[0.06] p-4 md:col-span-2">
                <label className="mb-2 block text-sm font-medium text-slate-100">Upload do arquivo</label>
                <input
                  accept={acceptedFiles}
                  className="block w-full text-sm text-slate-200 file:mr-4 file:rounded-2xl file:border-0 file:bg-white file:px-4 file:py-2 file:font-semibold file:text-slate-950"
                  disabled={uploading}
                  onChange={(event) => {
                    const file = event.target.files?.[0]
                    if (file) {
                      onUploadAsset(index, file)
                    }
                    event.target.value = ""
                  }}
                  type="file"
                />
                <p className="mt-3 text-xs leading-5 text-slate-300">
                  {uploading
                    ? "Enviando arquivo..."
                    : card.asset_name
                      ? `Arquivo enviado: ${card.asset_name}`
                      : "Voce pode enviar o arquivo agora ou manter uma URL manual no campo abaixo."}
                </p>
              </div>
            ) : null}
            <FieldInput
              label={isUploadable ? "URL publica ou gerada pelo upload" : "URL do recurso"}
              placeholder="https://..."
              value={card.asset_url}
              onChange={(value) => onChange(index, { asset_url: value })}
            />
            <FieldInput
              label="Texto do botao (opcional)"
              placeholder="Abrir material"
              value={card.button_label}
              onChange={(value) => onChange(index, { button_label: value })}
            />
          </>
        ) : null}
      </div>

      <p className="mt-3 text-xs leading-5 text-slate-400">{getCardTypeHint(card.asset_type)}</p>

      <div className="mt-4">
        <p className="mb-2 text-xs uppercase tracking-[0.3em] text-slate-500">preview</p>
        <LessonCardDisplay card={card} compact />
      </div>
    </article>
  )
}

function LessonCardDisplay({ card, compact = false }) {
  const body = card.body?.trim()
  const assetUrl = card.asset_url?.trim()
  const buttonLabel =
    card.button_label?.trim() ||
    (card.asset_type === "pdf"
      ? "Abrir PDF"
      : card.asset_type === "video"
        ? "Abrir video"
        : card.asset_type === "imagem"
          ? "Abrir imagem"
          : "Abrir recurso")

  return (
    <article className={`rounded-3xl border border-white/10 bg-slate-950/40 ${compact ? "p-4" : "p-5"}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className={`${compact ? "text-base" : "text-lg"} font-semibold text-white`}>{card.title || "Card"}</h3>
        <span className="rounded-full bg-white/[0.08] px-3 py-1 text-[11px] uppercase tracking-[0.24em] text-slate-300">
          {CARD_TYPE_LABELS[card.asset_type] ?? "Card"}
        </span>
      </div>

      {body ? <p className="mt-3 text-sm leading-6 text-slate-300">{body}</p> : null}

      {card.asset_type !== "texto" && assetUrl ? <div className="mt-4"><LessonAssetPreview card={card} compact={compact} /></div> : null}

      {card.asset_type !== "texto" && assetUrl ? (
        <a className="soft-button-muted mt-4 w-full" href={assetUrl} rel="noreferrer" target="_blank">
          {buttonLabel}
        </a>
      ) : null}
    </article>
  )
}

function LessonAssetPreview({ card, compact = false }) {
  const assetUrl = card.asset_url?.trim()

  if (!assetUrl) {
    return (
      <div className="rounded-2xl border border-dashed border-white/10 bg-white/[0.03] p-4 text-sm text-slate-400">
        Adicione uma URL para visualizar o recurso.
      </div>
    )
  }

  if (card.asset_type === "imagem") {
    return <img alt={card.title || "Imagem da aula"} className={`w-full rounded-2xl object-cover ${compact ? "max-h-56" : "max-h-[360px]"}`} src={assetUrl} />
  }

  if (card.asset_type === "video") {
    if (isDirectVideo(assetUrl)) {
      return <video className={`w-full rounded-2xl bg-slate-950 ${compact ? "max-h-56" : "max-h-[360px]"}`} controls src={assetUrl} />
    }

    return (
      <iframe
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        allowFullScreen
        className={`w-full rounded-2xl border border-white/10 bg-slate-950 ${compact ? "min-h-[220px]" : "min-h-[320px]"}`}
        src={toEmbeddableUrl(assetUrl)}
        title={card.title || "Video da aula"}
      />
    )
  }

  if (card.asset_type === "pdf" || card.asset_type === "embed") {
    return (
      <iframe
        className={`w-full rounded-2xl border border-white/10 bg-slate-950 ${compact ? "min-h-[260px]" : "min-h-[380px]"}`}
        src={card.asset_type === "embed" ? toEmbeddableUrl(assetUrl) : assetUrl}
        title={card.title || "Conteudo incorporado"}
      />
    )
  }

  if (card.asset_type === "link") {
    return (
      <div className="rounded-2xl border border-dashed border-surf/30 bg-surf/[0.08] p-4 text-sm leading-6 text-slate-200">
        Link externo pronto para abrir em uma nova aba.
      </div>
    )
  }

  return null
}

function ProgressPage({
  adminCourseProgress,
  adminProgressError,
  adminProgressLoading,
  courses,
  currentUser,
  onSelectCourse,
  progress,
  selectedCourseId,
}) {
  if (currentUser?.role === "admin") {
    const selectedCourse = courses.find((course) => String(course.id) === String(selectedCourseId))
    const averageProgress =
      adminCourseProgress.length > 0
        ? Math.round(adminCourseProgress.reduce((acc, item) => acc + item.percentage, 0) / adminCourseProgress.length)
        : 0
    const completedStudents = adminCourseProgress.filter((item) => item.percentage >= 100).length

    return (
      <div className="page-enter space-y-6">
        <section className="grid gap-5 lg:grid-cols-[1.25fr,0.75fr]">
          <div className="glass-panel p-6">
            <h1 className="text-3xl font-semibold text-white">Progresso por aluno</h1>
            <p className="mt-2 max-w-3xl text-sm leading-7 text-slate-300">
              Escolha uma turma para acompanhar a barra de progresso individual, a proxima aula de cada aluno e o ritmo geral da trilha.
            </p>
          </div>
          <div className="grid gap-4">
            <StatCard label="Matriculados" value={adminCourseProgress.length} accent="from-surf to-cyan-400" />
            <StatCard label="Media da turma" value={`${averageProgress}%`} accent="from-mango to-coral" />
            <StatCard label="Concluiram tudo" value={completedStudents} accent="from-emerald-400 to-lime-300" />
          </div>
        </section>

        <section className="glass-panel p-6">
          <div className="grid gap-4 lg:grid-cols-[1fr,320px] lg:items-end">
            <div>
              <h2 className="text-2xl font-semibold text-white">Turma em foco</h2>
              <p className="mt-1 text-sm text-slate-300">
                {selectedCourse
                  ? `Acompanhando ${selectedCourse.title} para enxergar a evolucao aluno por aluno.`
                  : "Selecione um curso para liberar a leitura individual da turma."}
              </p>
            </div>
            <div>
              <label className="mb-2 block text-sm font-medium text-slate-200">Curso</label>
              <select className="soft-input" onChange={(event) => onSelectCourse(event.target.value)} value={selectedCourseId ?? ""}>
                <option value="">Selecione um curso</option>
                {courses.map((course) => (
                  <option key={course.id} value={course.id}>
                    {course.title}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </section>

        {adminProgressError ? (
          <div className="rounded-2xl border border-coral/40 bg-coral/10 px-4 py-3 text-sm text-rose-100">{adminProgressError}</div>
        ) : null}

        {!selectedCourseId ? (
          <EmptyState title="Selecione um curso" text="Assim que a turma for escolhida, as barras de progresso dos alunos aparecem aqui." />
        ) : adminProgressLoading ? (
          <div className="glass-panel flex min-h-[24vh] items-center justify-center p-10 text-slate-200">Carregando progresso da turma...</div>
        ) : adminCourseProgress.length === 0 ? (
          <EmptyState title="Nenhum aluno matriculado" text="Quando houver matriculas nesta turma, o progresso individual sera listado aqui." />
        ) : (
          <section className="grid gap-5 xl:grid-cols-2">
            {adminCourseProgress.map((item) => (
              <article key={item.enrollment_id} className="glass-panel p-6">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <p className="text-xs uppercase tracking-[0.3em] text-slate-400">
                      grupo {item.group_number} - {item.status}
                    </p>
                    <h2 className="mt-2 text-2xl font-semibold text-white">{item.student_name}</h2>
                    <p className="mt-1 text-sm text-slate-300">{item.student_email || item.student_cpf}</p>
                  </div>
                  <span className="rounded-full bg-surf/[0.15] px-3 py-1 text-xs uppercase tracking-[0.25em] text-surf">
                    {item.percentage}%
                  </span>
                </div>
                <div className="mt-5">
                  <ProgressMeter percentage={item.percentage} />
                </div>
                <dl className="mt-5 space-y-2 text-sm text-slate-200">
                  <InfoRow label="Concluidas" value={`${item.completed_lessons}/${item.total_lessons}`} />
                  <InfoRow label="Liberadas" value={item.available_lessons} />
                  <InfoRow label="Proxima aula" value={item.next_lesson || "Curso finalizado"} />
                  <InfoRow label="CPF" value={item.student_cpf} />
                  <InfoRow label="Acesso ate" value={formatDate(item.access_expires_at)} />
                </dl>
              </article>
            ))}
          </section>
        )}
      </div>
    )
  }

  return (
    <div className="page-enter space-y-6">
      <div className="glass-panel p-6">
        <h1 className="text-3xl font-semibold text-white">Progresso consolidado</h1>
        <p className="mt-2 text-sm text-slate-300">
          Veja o percentual, a proxima aula e o periodo restante de acesso em cada curso.
        </p>
      </div>

      <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
        {progress.length === 0 ? (
          <EmptyState title="Sem progresso ainda" text="O indicador aparece assim que houver matriculas ativas e aulas cadastradas." />
        ) : (
          progress.map((item) => (
            <article key={item.course_id} className="glass-panel p-6">
              <div className="flex items-center justify-between gap-4">
                <h2 className="text-2xl font-semibold text-white">{item.course_title}</h2>
                <span className="rounded-full bg-surf/[0.15] px-3 py-1 text-xs uppercase tracking-[0.25em] text-surf">
                  {item.percentage}%
                </span>
              </div>
              <div className="mt-5">
                <ProgressMeter percentage={item.percentage} />
              </div>
              <dl className="mt-5 space-y-2 text-sm text-slate-200">
                <InfoRow label="Concluidas" value={`${item.completed_lessons}/${item.total_lessons}`} />
                <InfoRow label="Liberadas" value={item.available_lessons} />
                <InfoRow label="Proxima aula" value={item.next_lesson || "Curso finalizado"} />
                <InfoRow label="Acesso ate" value={formatDate(item.access_expires_at)} />
              </dl>
            </article>
          ))
        )}
      </section>
    </div>
  )
}

function LoginPage({ onLogin, onRegister, loading, notice, onNotice }) {
  const [mode, setMode] = useState("login")
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    role: "aluno",
    admin_code: "",
  })

  async function handleSubmit(event) {
    event.preventDefault()
    try {
      if (mode === "login") {
        await onLogin({ email: form.email, password: form.password })
        return
      }
      await onRegister(form)
    } catch (error) {
      onNotice({ type: "error", text: error.message })
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden px-4 py-10">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_15%_20%,rgba(255,179,71,0.18),transparent_22%),radial-gradient(circle_at_85%_15%,rgba(110,231,249,0.14),transparent_22%),radial-gradient(circle_at_50%_100%,rgba(255,127,80,0.16),transparent_25%)]" />
      <div className="relative grid w-full max-w-6xl gap-6 lg:grid-cols-[1.1fr,0.9fr]">
        <section className="glass-panel p-8 lg:p-10">
          <p className="rounded-full border border-white/10 bg-white/[0.08] px-4 py-2 text-xs uppercase tracking-[0.35em] text-surf">
            ead orbit
          </p>
          <h1 className="mt-6 max-w-2xl font-serif text-5xl text-white">
            Microservicos prontos para operar cursos, aulas e progresso sem friccao.
          </h1>
          <p className="mt-5 max-w-xl text-sm leading-7 text-slate-300">
            A plataforma combina autenticacao JWT, gateway central, bancos PostgreSQL isolados e uma experiencia React para acompanhar toda a jornada do aluno.
          </p>
          <div className="mt-8 grid gap-4 sm:grid-cols-3">
            <MiniPill title="Gateway unico" text="Rotas centralizadas para os 7 servicos." />
            <MiniPill title="Janela de matricula" text="Valida 5 a 1 semanas antes do inicio." />
            <MiniPill title="Liberacao semanal" text="A ordem das aulas e protegida por regra." />
          </div>
        </section>

        <form className="glass-panel p-8" onSubmit={handleSubmit}>
          <div className="mb-6 flex gap-3">
            <button
              className={mode === "login" ? "soft-button-primary flex-1" : "soft-button-muted flex-1"}
              onClick={() => setMode("login")}
              type="button"
            >
              Entrar
            </button>
            <button
              className={mode === "register" ? "soft-button-primary flex-1" : "soft-button-muted flex-1"}
              onClick={() => setMode("register")}
              type="button"
            >
              Criar conta
            </button>
          </div>

          <h2 className="text-3xl font-semibold text-white">{mode === "login" ? "Acesse sua area" : "Abra sua conta"}</h2>
          <p className="mt-2 text-sm text-slate-300">
            {mode === "login"
              ? "Use email e senha para entrar no dashboard."
              : "Cadastre um novo usuario. Para admin, informe o codigo administrativo configurado no ambiente."}
          </p>

          {notice ? (
            <div
              className={`mt-5 rounded-2xl border px-4 py-3 text-sm ${
                notice.type === "success"
                  ? "border-emerald-400/40 bg-emerald-500/10 text-emerald-100"
                  : "border-coral/40 bg-coral/10 text-rose-100"
              }`}
            >
              {notice.text}
            </div>
          ) : null}

          <div className="mt-6 space-y-4">
            {mode === "register" ? (
              <FieldInput
                label="Nome"
                minLength={3}
                onChange={(value) => setForm((prev) => ({ ...prev, name: value }))}
                required
                value={form.name}
              />
            ) : null}
            <FieldInput
              label="Email"
              onChange={(value) => setForm((prev) => ({ ...prev, email: value }))}
              required
              type="email"
              value={form.email}
            />
            <FieldInput
              label="Senha"
              minLength={6}
              type="password"
              value={form.password}
              onChange={(value) => setForm((prev) => ({ ...prev, password: value }))}
              required
            />
            {mode === "register" ? (
              <>
                <div>
                  <label className="mb-2 block text-sm font-medium text-slate-200">Perfil</label>
                  <select
                    className="soft-input"
                    onChange={(event) => setForm((prev) => ({ ...prev, role: event.target.value }))}
                    value={form.role}
                  >
                    <option value="aluno">Aluno</option>
                    <option value="admin">Admin</option>
                  </select>
                </div>
                {form.role === "admin" ? (
                  <FieldInput
                    label="Codigo administrativo"
                    required
                    value={form.admin_code}
                    onChange={(value) => setForm((prev) => ({ ...prev, admin_code: value }))}
                  />
                ) : null}
              </>
            ) : null}
          </div>

          <button className="soft-button-primary mt-8 w-full" disabled={loading} type="submit">
            {loading ? "Processando..." : mode === "login" ? "Entrar na plataforma" : "Criar conta e entrar"}
          </button>
        </form>
      </div>
    </div>
  )
}

function AppShell() {
  const navigate = useNavigate()
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY) ?? "")
  const [loading, setLoading] = useState(Boolean(token))
  const [currentUser, setCurrentUser] = useState(null)
  const [profile, setProfile] = useState(null)
  const [states, setStates] = useState([])
  const [courses, setCourses] = useState([])
  const [enrollments, setEnrollments] = useState([])
  const [progress, setProgress] = useState([])
  const [payments, setPayments] = useState([])
  const [lessons, setLessons] = useState([])
  const [selectedCourseId, setSelectedCourseId] = useState("")
  const [adminCourseProgress, setAdminCourseProgress] = useState([])
  const [adminProgressLoading, setAdminProgressLoading] = useState(false)
  const [adminProgressError, setAdminProgressError] = useState("")
  const [notice, setNotice] = useState(null)

  async function hydrateSession(activeToken) {
    const me = await apiFetch("/auth/me", { token: activeToken })
    const userId = String(me.id)
    const [profileList, statesList, coursesList, enrollmentList, progressList, paymentList] = await Promise.all([
      apiFetch(`/users?auth_user_id=${userId}`, { token: activeToken }),
      apiFetch("/users/locations/states", { token: activeToken }).catch(() => []),
      apiFetch("/courses", { token: activeToken }),
      apiFetch(`/enrollments/user/${userId}`, { token: activeToken }),
      apiFetch(`/progress/${userId}`, { token: activeToken }),
      apiFetch(`/payments/${userId}`, { token: activeToken }),
    ])

    startTransition(() => {
      const availableCourseIds = new Set([
        ...coursesList.map((course) => String(course.id)),
        ...enrollmentList.map((enrollment) => String(enrollment.course_id)),
      ])
      const fallbackCourseId = (enrollmentList[0]?.course_id ?? coursesList[0]?.id ?? "").toString()
      const nextSelectedCourseId = selectedCourseId && availableCourseIds.has(String(selectedCourseId)) ? selectedCourseId : fallbackCourseId

      setCurrentUser(me)
      setProfile(profileList[0] ?? null)
      setStates(statesList)
      setCourses(coursesList)
      setEnrollments(enrollmentList)
      setProgress(progressList)
      setPayments(paymentList)
      setSelectedCourseId(nextSelectedCourseId)
    })

    return me
  }

  async function refreshSession(activeToken = token) {
    if (!activeToken) return
    setLoading(true)
    try {
      await hydrateSession(activeToken)
    } catch (error) {
      localStorage.removeItem(TOKEN_KEY)
      setToken("")
      setCurrentUser(null)
      setProfile(null)
      setCourses([])
      setEnrollments([])
      setProgress([])
      setPayments([])
      setLessons([])
      setAdminCourseProgress([])
      setAdminProgressLoading(false)
      setAdminProgressError("")
      setNotice({ type: "error", text: error.message })
      navigate("/login")
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (token) {
      refreshSession(token)
    }
  }, [])

  useEffect(() => {
    async function loadLessons() {
      if (!token || !selectedCourseId) {
        setLessons([])
        return
      }
      try {
        const data = await apiFetch(`/lessons/course/${selectedCourseId}`, { token })
        setLessons(data)
      } catch {
        setLessons([])
      }
    }

    loadLessons()
  }, [selectedCourseId, token])

  useEffect(() => {
    let cancelled = false

    async function loadAdminCourseProgress() {
      if (!token || currentUser?.role !== "admin" || !selectedCourseId) {
        setAdminCourseProgress([])
        setAdminProgressError("")
        setAdminProgressLoading(false)
        return
      }

      setAdminProgressLoading(true)
      setAdminProgressError("")
      try {
        const data = await apiFetch(`/progress/course/${selectedCourseId}/students`, { token })
        if (cancelled) return
        startTransition(() => {
          setAdminCourseProgress(data)
          setAdminProgressError("")
        })
      } catch (error) {
        if (cancelled) return
        startTransition(() => {
          setAdminCourseProgress([])
          setAdminProgressError(error.message)
        })
      } finally {
        if (!cancelled) {
          setAdminProgressLoading(false)
        }
      }
    }

    loadAdminCourseProgress()
    return () => {
      cancelled = true
    }
  }, [currentUser?.role, selectedCourseId, token])

  async function handleLogin(credentials) {
    setLoading(true)
    try {
      const data = await apiFetch("/auth/login", { method: "POST", body: credentials })
      localStorage.setItem(TOKEN_KEY, data.access_token)
      setToken(data.access_token)
      const me = await hydrateSession(data.access_token)
      setNotice({ type: "success", text: "Sessao iniciada com sucesso." })
      navigate(getDefaultRoute(me))
    } finally {
      setLoading(false)
    }
  }

  async function handleRegister(payload) {
    setLoading(true)
    try {
      await apiFetch("/auth/register", { method: "POST", body: payload })
      await handleLogin({ email: payload.email, password: payload.password })
      setNotice({ type: "success", text: "Conta criada e autenticada." })
    } finally {
      setLoading(false)
    }
  }

  async function handleLoadCities(stateCode) {
    if (!token || !stateCode) return []
    return apiFetch(`/users/locations/cities?state_code=${encodeURIComponent(stateCode)}`, { token })
  }

  async function handleSaveProfile(form) {
    const cpf = form.cpf.trim()
    if (!/^(?:[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2})$/.test(cpf)) {
      throw new Error("Informe um CPF com 11 dígitos, com ou sem pontuação.")
    }
    const payload = {
      auth_user_id: String(currentUser.id),
      cpf: cpf.replace(/[.-]/g, ""),
      name: form.name.trim(),
      email: form.email.trim().toLowerCase(),
      whatsapp: form.whatsapp,
      telegram: form.telegram,
      state_id: form.state_id ? Number(form.state_id) : undefined,
      city_id: form.city_id ? Number(form.city_id) : undefined,
      city: form.city,
      state: form.state,
      education_level: form.education_level,
    }

    if (profile?.id) {
      await apiFetch(`/users/${profile.id}`, { token, method: "PUT", body: payload })
    } else {
      await apiFetch("/users", { token, method: "POST", body: payload })
    }
    await refreshSession()
  }

  async function handleEnroll(course) {
    if (currentUser?.role !== "admin" && !profile?.cpf) {
      throw new Error("Complete o perfil com CPF antes de se matricular.")
    }

    const cpf = profile?.cpf
    await apiFetch("/enrollments", {
      token,
      method: "POST",
      body: {
        course_id: course.id,
        cpf,
      },
    })
    await refreshSession()
    setNotice({ type: "success", text: `Matricula confirmada em ${course.title}.` })
    navigate("/dashboard")
  }

  async function handleCreateCourse(courseForm) {
    const payload = {
      ...courseForm,
      price: Number(courseForm.price),
      capacity: Number(courseForm.capacity),
    }
    const createdCourse = await apiFetch("/courses", {
      token,
      method: "POST",
      body: payload,
    })
    await refreshSession()
    setSelectedCourseId(String(createdCourse.id))
    return createdCourse
  }

  async function handleUpdateCourse(courseId, courseForm) {
    const payload = {
      ...courseForm,
      price: Number(courseForm.price),
      capacity: Number(courseForm.capacity),
    }
    const updatedCourse = await apiFetch(`/courses/${courseId}`, {
      token,
      method: "PUT",
      body: payload,
    })
    await refreshSession()
    setSelectedCourseId(String(updatedCourse.id))
    return updatedCourse
  }

  async function handleDeleteCourse(courseId) {
    await apiFetch(`/courses/${courseId}`, {
      token,
      method: "DELETE",
    })
    await refreshSession()
  }

  async function handleUploadLessonAsset(file, assetType) {
    const formData = new FormData()
    formData.append("file", file)
    if (assetType) {
      formData.append("asset_type", assetType)
    }
    return apiFetch("/lessons/assets/upload", {
      token,
      method: "POST",
      body: formData,
    })
  }

  async function handleCreateLesson(lessonForm) {
    const courseId = String(lessonForm.course_id)
    const createdLesson = await apiFetch("/lessons", { token, method: "POST", body: lessonForm })
    const data = await apiFetch(`/lessons/course/${courseId}`, { token })
    setSelectedCourseId(courseId)
    setLessons(data)
    return createdLesson
  }

  async function handleLoadExam(lessonId) {
    return apiFetch(`/lessons/${lessonId}/exam`, { token })
  }

  async function handleLoadExamStatus(lessonId, userId) {
    return apiFetch(`/lessons/${lessonId}/exam/status/${userId}`, { token })
  }

  async function handleSubmitExamAttempt(lessonId, answers) {
    return apiFetch(`/lessons/${lessonId}/exam/attempts`, {
      token,
      method: "POST",
      body: { answers },
    })
  }

  async function handleGenerateEnadeTemplate(lessonId) {
    await apiFetch(`/lessons/${lessonId}/exam/template`, {
      token,
      method: "POST",
    })
    if (selectedCourseId) {
      const data = await apiFetch(`/lessons/course/${selectedCourseId}`, { token })
      setLessons(data)
    }
  }

  async function handleLoadWeeklySettlements() {
    return apiFetch("/payments/settlements/weekly", { token })
  }

  async function handleRunWeeklySettlement(payload) {
    return apiFetch("/payments/settlements/weekly/run", {
      token,
      method: "POST",
      body: payload,
    })
  }

  async function handleCompleteLesson(courseId, lessonId, extraPayload) {
    await apiFetch("/progress", {
      token,
      method: "POST",
      body: {
        user_id: String(currentUser.id),
        course_id: courseId,
        lesson_id: lessonId,
        ...(extraPayload ?? {}),
      },
    })
    await refreshSession()
    const data = await apiFetch(`/lessons/course/${courseId}`, { token })
    setLessons(data)
    const msg = extraPayload?.payment
      ? extraPayload.payment.billing_mode === "weekly_debit"
        ? "Debito semanal agendado e progresso atualizado."
        : "Pagamento aprovado e progresso atualizado."
      : "Progresso atualizado."
    setNotice({ type: "success", text: msg })
  }

  function handleLogout() {
    localStorage.removeItem(TOKEN_KEY)
    setToken("")
    setCurrentUser(null)
    setProfile(null)
    setCourses([])
    setEnrollments([])
    setProgress([])
    setPayments([])
    setLessons([])
    setAdminCourseProgress([])
    setAdminProgressLoading(false)
    setAdminProgressError("")
    setNotice(null)
    navigate("/login")
  }

  if (!token) {
    return (
      <Routes>
        <Route
          element={
            <LoginPage
              loading={loading}
              notice={notice}
              onLogin={handleLogin}
              onNotice={setNotice}
              onRegister={handleRegister}
            />
          }
          path="*"
        />
      </Routes>
    )
  }

  const navItems =
    currentUser?.role === "admin"
      ? [
          ["/admin", "Studio Admin"],
          ["/dashboard", "Visao geral"],
          ["/courses", "Cursos"],
          ["/lessons", "Aulas"],
          ["/progress", "Progresso da turma"],
        ]
      : [
          ["/dashboard", "Dashboard"],
          ["/courses", "Cursos"],
          ["/lessons", "Aulas"],
          ["/progress", "Progresso"],
        ]

  return (
    <div className="min-h-screen">
      <div className="mx-auto flex min-h-screen max-w-[1600px] flex-col gap-6 px-4 py-5 lg:flex-row lg:px-6">
        <aside className="glass-panel h-fit w-full p-5 lg:sticky lg:top-5 lg:w-72">
          <div className="rounded-3xl bg-gradient-to-br from-surf/20 via-white/5 to-mango/20 p-5">
            <p className="text-xs uppercase tracking-[0.35em] text-surf">ead orbit</p>
            <h1 className="mt-3 text-2xl font-semibold text-white">{currentUser?.name}</h1>
            <p className="mt-1 text-sm text-slate-300">{currentUser?.role}</p>
          </div>
          <nav className="mt-6 space-y-2">
            {navItems.map(([href, label]) => (
              <NavLink
                key={href}
                className={({ isActive }) =>
                  `block rounded-2xl px-4 py-3 text-sm font-semibold transition ${
                    isActive ? "bg-white text-slate-950" : "bg-white/[0.06] text-slate-200 hover:bg-white/10"
                  }`
                }
                to={href}
              >
                {label}
              </NavLink>
            ))}
          </nav>
          <button className="soft-button-muted mt-6 w-full" onClick={handleLogout} type="button">
            Sair
          </button>
        </aside>

        <main className="flex-1 py-1">
          {loading ? (
            <div className="glass-panel flex min-h-[40vh] items-center justify-center p-10 text-slate-200">
              Carregando painel...
            </div>
          ) : (
            <Routes>
              <Route
                element={
                  <DashboardPage
                    courses={courses}
                    currentUser={currentUser}
                    enrollments={enrollments}
                    notice={notice}
                    onLoadCities={handleLoadCities}
                    onNotice={setNotice}
                    onSaveProfile={handleSaveProfile}
                    payments={payments}
                    profile={profile}
                    progress={progress}
                    states={states}
                  />
                }
                path="/dashboard"
              />
              <Route
                element={
                  <CoursesPage
                    courses={courses}
                    currentUser={currentUser}
                    enrollments={enrollments}
                    notice={notice}
                    onEnroll={handleEnroll}
                    profile={profile}
                  />
                }
                path="/courses"
              />
              <Route
                element={
                  <LessonsPage
                    courses={courses}
                    currentUser={currentUser}
                    enrollments={enrollments}
                    lessons={lessons}
                    notice={notice}
                    onCompleteLesson={handleCompleteLesson}
                    onLoadExam={handleLoadExam}
                    onLoadExamStatus={handleLoadExamStatus}
                    onNotice={setNotice}
                    onSelectCourse={setSelectedCourseId}
                    onSubmitExamAttempt={handleSubmitExamAttempt}
                    payments={payments}
                    progress={progress}
                    selectedCourseId={selectedCourseId}
                  />
                }
                path="/lessons"
              />
              <Route
                element={
                  currentUser?.role === "admin" ? (
                    <AdminStudioPage
                      courses={courses}
                      lessons={lessons}
                      notice={notice}
                      onCreateCourse={handleCreateCourse}
                      onCreateLesson={handleCreateLesson}
                      onDeleteCourse={handleDeleteCourse}
                      onGenerateEnadeTemplate={handleGenerateEnadeTemplate}
                      onLoadWeeklySettlements={handleLoadWeeklySettlements}
                      onNotice={setNotice}
                      onRunWeeklySettlement={handleRunWeeklySettlement}
                      onSelectCourse={setSelectedCourseId}
                      onUpdateCourse={handleUpdateCourse}
                      onUploadLessonAsset={handleUploadLessonAsset}
                      selectedCourseId={selectedCourseId}
                    />
                  ) : (
                    <Navigate replace to="/dashboard" />
                  )
                }
                path="/admin"
              />
              <Route
                element={
                  <ProgressPage
                    adminCourseProgress={adminCourseProgress}
                    adminProgressError={adminProgressError}
                    adminProgressLoading={adminProgressLoading}
                    courses={courses}
                    currentUser={currentUser}
                    onSelectCourse={setSelectedCourseId}
                    progress={progress}
                    selectedCourseId={selectedCourseId}
                  />
                }
                path="/progress"
              />
              <Route element={<Navigate replace to={getDefaultRoute(currentUser)} />} path="*" />
            </Routes>
          )}
        </main>
      </div>
    </div>
  )
}

function App() {
  return <AppShell />
}

function StatCard({ label, value, accent }) {
  return (
    <article className={`rounded-3xl bg-gradient-to-br ${accent} p-[1px]`}>
      <div className="rounded-[calc(1.5rem-1px)] bg-slate-950/90 p-5">
        <p className="text-xs uppercase tracking-[0.3em] text-slate-400">{label}</p>
        <p className="mt-4 text-3xl font-semibold text-white">{value}</p>
      </div>
    </article>
  )
}

function FieldInput({ label, onChange, type = "text", value, ...inputProps }) {
  return (
    <div>
      <label className="mb-2 block text-sm font-medium text-slate-200">{label}</label>
      <input
        className="soft-input"
        onChange={(event) => onChange(event.target.value)}
        type={type}
        value={value}
        {...inputProps}
      />
    </div>
  )
}

function InfoRow({ label, value }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <dt className="text-slate-400">{label}</dt>
      <dd className="text-right text-white">{value}</dd>
    </div>
  )
}

function ProgressMeter({ percentage }) {
  const clampedPercentage = Math.max(0, Math.min(100, Number(percentage ?? 0)))

  return (
    <div className="h-3 overflow-hidden rounded-full bg-white/10">
      <div
        className="h-full rounded-full bg-gradient-to-r from-surf to-mango transition-[width] duration-500"
        style={{ width: `${clampedPercentage}%` }}
      />
    </div>
  )
}

function EmptyState({ title, text }) {
  return (
    <div className="glass-panel p-6 text-center">
      <h3 className="text-xl font-semibold text-white">{title}</h3>
      <p className="mt-2 text-sm leading-6 text-slate-300">{text}</p>
    </div>
  )
}

function MiniPill({ title, text }) {
  return (
    <div className="rounded-3xl border border-white/10 bg-slate-950/40 p-4">
      <p className="text-sm font-semibold text-white">{title}</p>
      <p className="mt-2 text-xs leading-6 text-slate-300">{text}</p>
    </div>
  )
}

export default App
