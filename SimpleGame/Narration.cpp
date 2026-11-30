#include "stdafx.h"
#include "Narration.h"
#include "Renderer.h"
#include "Text.h"

#include <algorithm>

namespace
{
	const float LINE_SEC = 3.4f;
	const float TYPE_SPEED = 26.f;	// 초당 글자
	const float LINE_Y = -170.f;	// 체력 막대 위

	std::vector<std::wstring> g_lines;
	float g_line_time = 0.f;
}

void QueueNarration(const std::vector<std::wstring>& lines)
{
	for (const std::wstring& line : lines)
	{
		g_lines.push_back(line);
	}
}

void UpdateNarration(float real_seconds)
{
	if (g_lines.empty())
	{
		return;
	}

	g_line_time += real_seconds;
	if (g_line_time >= LINE_SEC)
	{
		g_lines.erase(g_lines.begin());
		g_line_time = 0.f;
	}
}

void DrawNarration(Renderer* renderer)
{
	if (g_lines.empty())
	{
		return;
	}

	// 처음 0.3 초 차오르고 마지막 0.4 초 사위어 간다
	float alpha = std::min(g_line_time / 0.3f, 1.f);
	if (g_line_time > LINE_SEC - 0.4f)
	{
		alpha = std::max(0.f, (LINE_SEC - g_line_time) / 0.4f);
	}

	// 띠는 다 친 줄 폭으로 미리 깐다. 글자가 칠 때마다 띠가 늘면 눈에 걸린다
	const std::wstring& line = g_lines.front();
	const size_t shown = std::min(line.size(), static_cast<size_t>(g_line_time * TYPE_SPEED) + 1);

	renderer->DrawSolidBox(0.f, LINE_Y - 12.f, MeasureString(line) + 48.f, 34.f, 0.02f, 0.015f, 0.01f, 0.6f);
	DrawStringShadow(renderer, line.substr(0, shown), 0.f, LINE_Y, TEXT_ALIGN_CENTER, 0.95f, 0.92f, 0.86f, alpha);
}
