#pragma once

class Renderer;

// 이야기 흐름. 첫 의뢰(튜토리얼 퀘스트)부터 메인 퀘스트 줄기
void UpdateStory();	// 첫 틱에 검을 쥐여 주고 첫 의뢰를 준다
void SkipStoryOpening();	// 시험 장치. 첫 의뢰를 건너뛰고 그다음 단계부터
void OnStoryStepReported(int32 step);	// 메인 퀘스트 한 단계를 넘겼다
void DrawStoryOverlay(Renderer* renderer);	// 첫 의뢰 목표와 조작 안내
bool IsStoryGuideShown();	// 위 안내 칸이 떠 있다. 시작 조작 안내는 그동안 쉰다
