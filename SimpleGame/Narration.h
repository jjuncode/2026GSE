#pragma once

#include <string>
#include <vector>

class Renderer;

// 게임을 멈추지 않는 자막. 메인 퀘스트를 받고 넘길 때 체력 막대 위에 한 줄씩
void QueueNarration(const std::vector<std::wstring>& lines);
void UpdateNarration(float real_seconds);
void DrawNarration(Renderer* renderer);
