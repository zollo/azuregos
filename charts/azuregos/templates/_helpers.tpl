{{/* Names, labels and images come from the zollo-app library chart (zollo/platform). */}}
{{- define "azuregos.name" -}}{{ include "zollo-app.name" . }}{{- end }}
{{- define "azuregos.fullname" -}}{{ include "zollo-app.fullname" . }}{{- end }}
{{- define "azuregos.chart" -}}{{ include "zollo-app.chart" . }}{{- end }}
{{- define "azuregos.labels" -}}{{ include "zollo-app.labels" . }}{{- end }}
{{/* Selector labels for one component: include "azuregos.selectorLabels" (list . "backend") */}}
{{- define "azuregos.selectorLabels" -}}{{ include "zollo-app.selectorLabels" . }}{{- end }}
{{- define "azuregos.tag" -}}{{ include "zollo-app.tag" . }}{{- end }}
{{- define "azuregos.backendImage" -}}{{ include "zollo-app.image" (list . .Values.image.backend) }}{{- end }}
{{- define "azuregos.frontendImage" -}}{{ include "zollo-app.image" (list . .Values.image.frontend) }}{{- end }}

{{- define "azuregos.secretName" -}}
{{- .Values.existingSecret | default (printf "%s-secrets" (include "azuregos.fullname" .)) }}
{{- end }}

{{- define "azuregos.postgresHost" -}}
{{- if .Values.postgresql.enabled }}
{{- printf "%s-postgres" (include "azuregos.fullname" .) }}
{{- else }}
{{- required "externalDatabase.host is required when postgresql.enabled is false" .Values.externalDatabase.host }}
{{- end }}
{{- end }}

{{- define "azuregos.postgresPort" -}}
{{- if .Values.postgresql.enabled }}5432{{ else }}{{ .Values.externalDatabase.port }}{{ end }}
{{- end }}

{{- define "azuregos.postgresUser" -}}
{{- if .Values.postgresql.enabled }}{{ .Values.postgresql.user }}{{ else }}{{ .Values.externalDatabase.user }}{{ end }}
{{- end }}

{{- define "azuregos.postgresDatabase" -}}
{{- if .Values.postgresql.enabled }}{{ .Values.postgresql.database }}{{ else }}{{ .Values.externalDatabase.database }}{{ end }}
{{- end }}

{{- define "azuregos.redisUrl" -}}
{{- if .Values.redis.enabled }}
{{- printf "redis://%s-redis:6379/0" (include "azuregos.fullname" .) }}
{{- else }}
{{- required "externalRedis.url is required when redis.enabled is false" .Values.externalRedis.url }}
{{- end }}
{{- end }}

{{/* envFrom shared by the backend, worker and migration init container */}}
{{- define "azuregos.envFrom" -}}
- configMapRef:
    name: {{ include "azuregos.fullname" . }}-config
- secretRef:
    name: {{ include "azuregos.secretName" . }}
{{- end }}

{{/* Restart pods when the chart-managed config or secret changes */}}
{{- define "azuregos.configChecksum" -}}
checksum/config: {{ include (print $.Template.BasePath "/configmap.yaml") . | sha256sum }}
{{- if not .Values.existingSecret }}
checksum/secret: {{ include (print $.Template.BasePath "/secret.yaml") . | sha256sum }}
{{- end }}
{{- end }}
