#include "stdafx.h"
#include "Story.h"
#include "GameConfig.h"
#include "GameData.h"
#include "Instance.h"
#include "Narration.h"
#include "Player.h"
#include "Quest.h"
#include "Renderer.h"
#include "Text.h"

#include <algorithm>
#include <array>
#include <string>
#include <vector>

namespace
{
	constexpr int32 STEP_TUTORIAL = 0;	// 첫 메인 퀘스트가 튜토리얼

	bool g_started = false;

	// 맨손으로 시작하면 첫 클릭부터 "무기를 장착하세요" 에 막힌다
	void EquipStartingSword()
	{
		Player& player = MutablePlayer();
		const int32 sword = player.m_inventory.FindFirst(ITEM_ID_SWORD);
		if (player.HasWeapon() == false && sword >= 0)
		{
			UseBagItem(sword);
		}
	}

	const Quest* FindTutorialQuest()
	{
		for (const Quest& quest : GetActiveQuests())
		{
			if (quest.is_story && quest.story_step == STEP_TUTORIAL)
			{
				return &quest;
			}
		}

		return nullptr;
	}
}

void UpdateStory()
{
	// 시작할 때 바로 안 주고 첫 틱까지 미룬다. 시험 장치가 그 사이에 첫 의뢰까지 건너뛴다
	if (g_started)
	{
		return;
	}

	g_started = true;
	EquipStartingSword();
	StartStoryQuest(STEP_TUTORIAL);
}

void SkipStoryOpening()
{
	if (g_started)
	{
		return;
	}

	g_started = true;
	StartStoryQuest(STEP_TUTORIAL + 1);
}

void OnStoryStepReported(int32 step)
{
	const std::vector<StoryStep>& steps = GetStorySteps();
	if (step < 0 || step >= static_cast<int32>(steps.size()))
	{
		return;
	}

	const StoryStep& story = steps[static_cast<size_t>(step)];
	QueueNarration(story.outro);

	if (story.reveal.empty() == false)
	{
		RevealInstance(story.reveal);
	}

	StartStoryQuest(step + 1);
}

bool IsStoryGuideShown()
{
	return FindTutorialQuest() != nullptr;
}

void DrawStoryOverlay(Renderer* renderer)
{
	const Quest* quest = FindTutorialQuest();
	if (quest == nullptr)
	{
		return;
	}

	std::wstring goal = quest->title + L" — " + DescribeQuestGoal(*quest, true);
	if (quest->state == QUEST_STATE_DONE)
	{
		// 보고는 게시판 앞 F 뿐이다. 처음엔 이걸 모른다
		goal = quest->title + L" — 게시판에서 F 로 보고";
	}

	const std::array<std::wstring, 6> lines =
	{
		L"WASD 이동   좌클릭 베기",
		L"Space 대쉬   Shift 구르기",
		L"우클릭 패링 ( 길게 누르면 가드 )",
		L"칼날이 번쩍일 때 패링, 쿨 감소",
		L"금빛 길이 목적지로 이끈다",
		L"F 줍기 · 보고   H 조작 전체",
	};

	// 왼쪽 위. 가운데 위 460 폭은 마을 이름 배너 자리라 그 앞에서 끝나게 줄을 짧게 끊었다
	const float padding = 14.f;
	const float title_gap = 34.f;
	const float line_gap = 26.f;
	const float left = -static_cast<float>(WINDOW_SIZE_X) * 0.5f + 16.f;
	const float top = static_cast<float>(WINDOW_SIZE_Y) * 0.5f - 16.f;

	float width = MeasureString(goal);
	for (const std::wstring& line : lines)
	{
		width = std::max(width, MeasureString(line));
	}

	const float height = padding * 2.f + title_gap + line_gap * static_cast<float>(lines.size() - 1) + GetLineHeight();
	renderer->DrawSolidBox(left + width * 0.5f + padding, top - height * 0.5f, width + padding * 2.f, height, 0.02f, 0.01f, 0.03f, 0.6f);

	const float text_x = left + padding;
	float y = top - padding;
	DrawStringOutline(renderer, goal, text_x, y, TEXT_ALIGN_LEFT, 1, 1.f, 0.85f, 0.45f, 1.f);
	y -= title_gap;

	for (size_t index = 0; index < lines.size(); ++index)
	{
		float bright = 0.85f;
		if (index >= 3)
		{
			bright = 0.7f;
		}

		DrawStringShadow(renderer, lines[index], text_x, y, TEXT_ALIGN_LEFT, bright, bright * 0.94f, bright * 0.83f, 1.f);
		y -= line_gap;
	}
}
