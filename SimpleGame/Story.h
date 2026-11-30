#pragma once

class Renderer;

// 이야기 흐름. 첫 의뢰(튜토리얼 퀘스트)부터 메인 퀘스트
// play_opening 을 켜면 시작 컷신 -> 최강자로 그림자를 베는 튜토리얼 -> 최강자의 죽음 -> 첫 의뢰 다음 단계
void InitStory();	// 첫 구역을 세운 뒤 한 번
void SkipStoryOpening();	// 시험 장치. 컷신 · 튜토리얼 · 첫 의뢰를 건너뛰고 메인 퀘스트부터
void UpdateStory(float real_seconds);
void OnStoryStepReported(int32 step);	// 메인 퀘스트 한 단계를 넘겼다
void DrawStoryOverlay(Renderer* renderer);	// 튜토리얼 · 첫 의뢰 목표와 조작 안내
bool IsStoryGuideShown();	// 위 안내 칸이 떠 있다. 시작 조작 안내는 그동안 쉰다
bool IsStoryTutorial();
