"use client";

import { useEffect, useState, useMemo, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { getDevUserId } from "../../services/devSession";
import {
  getStudentSkillGraph,
  validateSkillGraph,
  StudentSkillGraphNode,
  SkillDependencyEdge,
  GraphValidation,
} from "../../services/api";
import { AppShell } from "../../components/layout/AppShell";

interface NodePosition {
  x: number;
  y: number;
  rank: number;
}

function RelBadge({ type }: { type?: string }) {
  if (type === "STRICT_PREREQUISITE") {
    return (
      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-rose-100 dark:bg-rose-900/40 text-rose-700 dark:text-rose-300 uppercase tracking-wider">
        Strict
      </span>
    );
  }
  if (type === "RECOMMENDED_FOUNDATION") {
    return (
      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300 uppercase tracking-wider">
        Recommended
      </span>
    );
  }
  return (
    <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-300 uppercase tracking-wider">
      Related
    </span>
  );
}

function masteryStyle(node: StudentSkillGraphNode) {
  if (node.evidence_status !== "available" || node.knowledge_estimate === null || node.observed_response_count === 0) {
    return {
      dot: "bg-slate-400",
      badge: "bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-400",
      accentBorder: "border-l-4 border-l-slate-300 dark:border-l-slate-600",
    };
  }
  const pct = node.knowledge_estimate * 100;
  if (pct >= 70) {
    return {
      dot: "bg-emerald-500",
      badge: "bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300",
      accentBorder: "border-l-4 border-l-emerald-500",
    };
  }
  if (pct >= 50) {
    return {
      dot: "bg-amber-500",
      badge: "bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300",
      accentBorder: "border-l-4 border-l-amber-500",
    };
  }
  return {
    dot: "bg-rose-500",
    badge: "bg-rose-50 dark:bg-rose-900/30 text-rose-700 dark:text-rose-300",
    accentBorder: "border-l-4 border-l-rose-500",
  };
}

export default function SkillGraphPage() {
  const router = useRouter();

  const [nodes, setNodes] = useState<StudentSkillGraphNode[]>([]);
  const [edges, setEdges] = useState<SkillDependencyEdge[]>([]);
  const [validation, setValidation] = useState<GraphValidation | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedSkillId, setSelectedSkillId] = useState<number | null>(null);
  const [selectedCategory, setSelectedCategory] = useState<string>("All");
  const [selectedRelFilter, setSelectedRelFilter] = useState<"ALL" | "STRICT" | "RECOMMENDED">("ALL");

  const [scale, setScale] = useState(0.75);
  const [pan, setPan] = useState({ x: 40, y: 30 });
  const [isDragging, setIsDragging] = useState(false);
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 });
  const [showLegend, setShowLegend] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const canvasRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const userId = getDevUserId();
    if (!userId) {
      router.replace("/onboarding");
      return;
    }

    Promise.all([getStudentSkillGraph(userId), validateSkillGraph()])
      .then(([graphData, valData]) => {
        setNodes(graphData.nodes);
        setEdges(graphData.edges);
        setValidation(valData);
      })
      .catch((e) => setError(e.message || "Failed to load skill graph"))
      .finally(() => setLoading(false));
  }, [router]);

  const categories = useMemo(() => {
    const set = new Set<string>();
    nodes.forEach((n) => {
      if (n.category) set.add(n.category);
    });
    return ["All", ...Array.from(set).sort()];
  }, [nodes]);

  const nodeMap = useMemo(() => new Map(nodes.map((n) => [n.skill_id, n])), [nodes]);

  const visibleEdges = useMemo(() => {
    if (selectedRelFilter === "STRICT") return edges.filter((e) => e.relationship_type === "STRICT_PREREQUISITE");
    if (selectedRelFilter === "RECOMMENDED") return edges.filter((e) => e.relationship_type === "RECOMMENDED_FOUNDATION");
    return edges;
  }, [edges, selectedRelFilter]);

  const prereqAdj = useMemo(() => {
    const map = new Map<number, number[]>();
    visibleEdges.forEach((e) => {
      const arr = map.get(e.dependent_skill_id) || [];
      arr.push(e.prerequisite_skill_id);
      map.set(e.dependent_skill_id, arr);
    });
    return map;
  }, [visibleEdges]);

  const depAdj = useMemo(() => {
    const map = new Map<number, number[]>();
    visibleEdges.forEach((e) => {
      const arr = map.get(e.prerequisite_skill_id) || [];
      arr.push(e.dependent_skill_id);
      map.set(e.prerequisite_skill_id, arr);
    });
    return map;
  }, [visibleEdges]);

  const { ancestorSet, descendantSet, directPrereqSet, directDepSet } = useMemo(() => {
    if (selectedSkillId === null) {
      return {
        ancestorSet: new Set<number>(),
        descendantSet: new Set<number>(),
        directPrereqSet: new Set<number>(),
        directDepSet: new Set<number>(),
      };
    }

    const directPrereqs = new Set(prereqAdj.get(selectedSkillId) || []);
    const directDeps = new Set(depAdj.get(selectedSkillId) || []);

    const ancestors = new Set<number>();
    const queueA = [...(prereqAdj.get(selectedSkillId) || [])];
    while (queueA.length > 0) {
      const curr = queueA.shift()!;
      if (!ancestors.has(curr) && curr !== selectedSkillId) {
        ancestors.add(curr);
        queueA.push(...(prereqAdj.get(curr) || []));
      }
    }

    const descendants = new Set<number>();
    const queueD = [...(depAdj.get(selectedSkillId) || [])];
    while (queueD.length > 0) {
      const curr = queueD.shift()!;
      if (!descendants.has(curr) && curr !== selectedSkillId) {
        descendants.add(curr);
        queueD.push(...(depAdj.get(curr) || []));
      }
    }

    return {
      ancestorSet: ancestors,
      descendantSet: descendants,
      directPrereqSet: directPrereqs,
      directDepSet: directDeps,
    };
  }, [selectedSkillId, prereqAdj, depAdj]);

  const layout = useMemo(() => {
    if (nodes.length === 0) return new Map<number, NodePosition>();

    const ranks = new Map<number, number>();
    nodes.forEach((n) => ranks.set(n.skill_id, 0));

    let changed = true;
    let iterations = 0;
    while (changed && iterations < nodes.length) {
      changed = false;
      iterations++;
      for (const e of edges) {
        const pRank = ranks.get(e.prerequisite_skill_id) || 0;
        const dRank = ranks.get(e.dependent_skill_id) || 0;
        if (pRank + 1 > dRank) {
          ranks.set(e.dependent_skill_id, pRank + 1);
          changed = true;
        }
      }
    }

    const rankGroups = new Map<number, number[]>();
    nodes.forEach((n) => {
      const r = ranks.get(n.skill_id) || 0;
      const group = rankGroups.get(r) || [];
      group.push(n.skill_id);
      rankGroups.set(r, group);
    });

    const positions = new Map<number, NodePosition>();
    const X_GAP = 280;
    const Y_GAP = 90;

    rankGroups.forEach((skillIds, rank) => {
      skillIds.sort((a, b) => {
        const nodeA = nodeMap.get(a)!;
        const nodeB = nodeMap.get(b)!;
        const catComp = (nodeA.category || "").localeCompare(nodeB.category || "");
        return catComp !== 0 ? catComp : nodeA.skill_name.localeCompare(nodeB.skill_name);
      });

      const startY = 80 + (rank % 2 === 1 ? 25 : 0);
      skillIds.forEach((id, idx) => {
        positions.set(id, { x: 100 + rank * X_GAP, y: startY + idx * Y_GAP, rank });
      });
    });

    return positions;
  }, [nodes, edges, nodeMap]);

  const selectedNode = selectedSkillId !== null ? nodeMap.get(selectedSkillId) : null;

  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    const zoomFactor = e.deltaY < 0 ? 1.1 : 0.9;
    setScale((prev) => Math.min(Math.max(0.3, prev * zoomFactor), 2.5));
  };

  const handleMouseDown = (e: React.MouseEvent) => {
    if (e.target === svgRef.current || (e.target as HTMLElement).tagName === "svg") {
      setIsDragging(true);
      setDragStart({ x: e.clientX - pan.x, y: e.clientY - pan.y });
    }
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (isDragging) {
      setPan({ x: e.clientX - dragStart.x, y: e.clientY - dragStart.y });
    }
  };

  const handleMouseUp = () => setIsDragging(false);

  const fitToView = () => {
    if (!canvasRef.current || layout.size === 0) {
      setScale(0.75);
      setPan({ x: 40, y: 30 });
      return;
    }
    const rect = canvasRef.current.getBoundingClientRect();
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    layout.forEach((p) => {
      minX = Math.min(minX, p.x - 95);
      maxX = Math.max(maxX, p.x + 95);
      minY = Math.min(minY, p.y - 10);
      maxY = Math.max(maxY, p.y + 60);
    });
    const graphW = Math.max(1, maxX - minX);
    const graphH = Math.max(1, maxY - minY);
    const pad = 32;
    const nextScale = Math.min(
      1.05,
      Math.max(0.32, Math.min((rect.width - pad * 2) / graphW, (rect.height - pad * 2) / graphH))
    );
    const nextPanX = (rect.width - graphW * nextScale) / 2 - minX * nextScale;
    const nextPanY = Math.max(pad - minY * nextScale, (rect.height - graphH * nextScale) / 2 - minY * nextScale);
    setScale(Number(nextScale.toFixed(2)));
    setPan({ x: Math.round(nextPanX), y: Math.round(nextPanY) });
  };

  useEffect(() => {
    if (!loading && layout.size > 0) {
      fitToView();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, layout.size]);

  const resetView = () => {
    setSelectedSkillId(null);
    fitToView();
  };

  if (loading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <p className="text-slate-500 dark:text-slate-400 font-medium animate-pulse">
            Loading Skill Dependency Graph…
          </p>
        </div>
      </AppShell>
    );
  }

  if (error) {
    return (
      <AppShell>
        <div className="flex items-center justify-center min-h-[60vh]">
          <div className="text-center p-8 bg-white dark:bg-[#13141a] rounded-2xl shadow-sm border border-rose-200 dark:border-rose-900/40 max-w-md space-y-4">
            <p className="text-rose-600 dark:text-rose-400 font-medium">{error}</p>
            <Link href="/dashboard" className="inline-block text-indigo-600 dark:text-indigo-400 hover:underline text-sm font-semibold">
              ← Back to Dashboard
            </Link>
          </div>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell fullBleed>
      <div className="flex flex-col h-[calc(100vh-3.5rem)] overflow-hidden">
        {/* Sub-header */}
        <div className="bg-white dark:bg-[#111520] border-b border-slate-200 dark:border-slate-800 px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3 flex-shrink-0">
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <span>🕸️</span> Technical Skill Dependency Graph
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {nodes.length} skills · {edges.length} prerequisite edges · Color-coded by your Skill Twin mastery
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {validation && (
              <div
                className={`px-3 py-1 rounded-full text-xs font-semibold flex items-center gap-1.5 border ${
                  validation.is_valid
                    ? "bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800"
                    : "bg-rose-50 dark:bg-rose-900/20 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800"
                }`}
              >
                <span className={`w-2 h-2 rounded-full ${validation.is_valid ? "bg-emerald-500" : "bg-rose-500"}`} />
                {validation.is_valid ? "DAG Verified" : "Graph Invalid"}
              </div>
            )}

            <div className="flex items-center bg-slate-100 dark:bg-white/5 rounded-xl p-0.5 border border-slate-200 dark:border-white/10">
              <button
                onClick={() => setScale((s) => Math.min(s + 0.15, 2.5))}
                className="px-2.5 py-1 text-xs font-semibold text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-white/10 rounded-lg transition-colors"
                title="Zoom In"
              >
                +
              </button>
              <button
                onClick={() => setScale((s) => Math.max(s - 0.15, 0.3))}
                className="px-2.5 py-1 text-xs font-semibold text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-white/10 rounded-lg transition-colors"
                title="Zoom Out"
              >
                -
              </button>
              <button
                onClick={resetView}
                className="px-2.5 py-1 text-xs font-semibold text-slate-700 dark:text-slate-300 hover:bg-white dark:hover:bg-white/10 rounded-lg transition-colors"
                title="Fit & Reset View"
              >
                Fit
              </button>
            </div>

            <button
              onClick={() => setShowLegend((v) => !v)}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition-colors ${
                showLegend
                  ? "bg-indigo-600 text-white border-indigo-600"
                  : "bg-slate-100 dark:bg-white/5 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-white/10 hover:bg-slate-200 dark:hover:bg-white/10"
              }`}
            >
              {showLegend ? "Hide Legend" : "Legend"}
            </button>
          </div>
        </div>

        {/* Filter bar */}
        <div className="bg-white dark:bg-[#111520] border-b border-slate-200 dark:border-slate-800 px-4 sm:px-6 py-2 flex items-center justify-between gap-4 overflow-x-auto flex-shrink-0 text-xs">
          <div className="flex items-center gap-1.5">
            <span className="font-semibold text-slate-500 dark:text-slate-400 mr-1">Domain:</span>
            {categories.map((cat) => (
              <button
                key={cat}
                onClick={() => setSelectedCategory(cat)}
                className={`px-3 py-1 rounded-full transition-all font-semibold whitespace-nowrap ${
                  selectedCategory === cat
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "bg-slate-100 dark:bg-white/5 text-slate-600 dark:text-slate-400 hover:bg-slate-200 dark:hover:bg-white/10"
                }`}
              >
                {cat}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5 pl-4 border-l border-slate-200 dark:border-slate-800">
            <span className="font-semibold text-slate-500 dark:text-slate-400 mr-1 whitespace-nowrap">Edge Type:</span>
            {(["ALL", "STRICT", "RECOMMENDED"] as const).map((r) => (
              <button
                key={r}
                onClick={() => setSelectedRelFilter(r)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-semibold transition-all whitespace-nowrap ${
                  selectedRelFilter === r
                    ? "bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow-sm"
                    : "bg-slate-100 dark:bg-white/5 text-slate-600 dark:text-slate-400 hover:bg-slate-200 dark:hover:bg-white/10"
                }`}
              >
                {r === "ALL" ? "All" : r === "STRICT" ? "Strict" : "Recommended"}
              </button>
            ))}
          </div>
        </div>

        {/* Canvas + Side Panel */}
        <div className="flex-1 min-h-0 relative flex overflow-hidden">
          <div
            ref={canvasRef}
            className="flex-1 min-w-0 bg-slate-50 dark:bg-[#090b10] relative cursor-grab active:cursor-grabbing overflow-hidden"
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onMouseUp={handleMouseUp}
            onWheel={handleWheel}
          >
            <svg ref={svgRef} className="w-full h-full select-none">
              <defs>
                <marker id="arrow-default" viewBox="0 0 10 10" refX="22" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#94a3b8" />
                </marker>
                <marker id="arrow-prereq" viewBox="0 0 10 10" refX="22" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#d97706" />
                </marker>
                <marker id="arrow-dep" viewBox="0 0 10 10" refX="22" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#6366f1" />
                </marker>
              </defs>

              <g transform={`translate(${pan.x}, ${pan.y}) scale(${scale})`}>
                {visibleEdges.map((edge) => {
                  const sourcePos = layout.get(edge.prerequisite_skill_id);
                  const targetPos = layout.get(edge.dependent_skill_id);
                  if (!sourcePos || !targetPos) return null;

                  const isDirectPrereqEdge = selectedSkillId !== null && edge.dependent_skill_id === selectedSkillId;
                  const isDirectDepEdge = selectedSkillId !== null && edge.prerequisite_skill_id === selectedSkillId;
                  const isAncestorEdge =
                    selectedSkillId !== null &&
                    ancestorSet.has(edge.prerequisite_skill_id) &&
                    (ancestorSet.has(edge.dependent_skill_id) || edge.dependent_skill_id === selectedSkillId);
                  const isDescendantEdge =
                    selectedSkillId !== null &&
                    descendantSet.has(edge.dependent_skill_id) &&
                    (descendantSet.has(edge.prerequisite_skill_id) || edge.prerequisite_skill_id === selectedSkillId);

                  let strokeColor = "#cbd5e1";
                  let strokeWidth = 1.5;
                  let markerId = "url(#arrow-default)";
                  let opacity = selectedSkillId === null ? 0.65 : 0.12;

                  if (isDirectPrereqEdge) {
                    strokeColor = "#d97706";
                    strokeWidth = 3;
                    markerId = "url(#arrow-prereq)";
                    opacity = 1.0;
                  } else if (isDirectDepEdge) {
                    strokeColor = "#6366f1";
                    strokeWidth = 3;
                    markerId = "url(#arrow-dep)";
                    opacity = 1.0;
                  } else if (isAncestorEdge) {
                    strokeColor = "#f59e0b";
                    strokeWidth = 2;
                    markerId = "url(#arrow-prereq)";
                    opacity = 0.85;
                  } else if (isDescendantEdge) {
                    strokeColor = "#818cf8";
                    strokeWidth = 2;
                    markerId = "url(#arrow-dep)";
                    opacity = 0.85;
                  }

                  const isDashed = edge.relationship_type === "RECOMMENDED_FOUNDATION";
                  const isDotted = edge.relationship_type === "RELATED_SKILL";
                  const strokeDash = isDashed ? "5 3" : isDotted ? "2 3" : undefined;

                  const dx = targetPos.x - sourcePos.x;
                  const pathData = `M ${sourcePos.x + 85} ${sourcePos.y + 22} C ${sourcePos.x + 85 + dx * 0.4} ${
                    sourcePos.y + 22
                  }, ${targetPos.x - 85 - dx * 0.4} ${targetPos.y + 22}, ${targetPos.x - 85} ${targetPos.y + 22}`;

                  return (
                    <path
                      key={`edge-${edge.id}`}
                      d={pathData}
                      fill="none"
                      stroke={strokeColor}
                      strokeWidth={strokeWidth}
                      strokeDasharray={strokeDash}
                      markerEnd={markerId}
                      opacity={opacity}
                    />
                  );
                })}

                {nodes.map((node) => {
                  const pos = layout.get(node.skill_id);
                  if (!pos) return null;

                  const isSelected = selectedSkillId === node.skill_id;
                  const isDirectPrereq = directPrereqSet.has(node.skill_id);
                  const isDirectDep = directDepSet.has(node.skill_id);
                  const isAncestor = ancestorSet.has(node.skill_id);
                  const isDescendant = descendantSet.has(node.skill_id);

                  const matchesCategory = selectedCategory === "All" || node.category === selectedCategory;
                  const mStyle = masteryStyle(node);

                  let cardBg = "bg-white dark:bg-[#13141a]";
                  let borderColor = "border-slate-200 dark:border-white/10";
                  let shadowClass = "shadow-sm";
                  let opacity = matchesCategory ? 1.0 : 0.25;

                  if (isSelected) {
                    borderColor = "border-indigo-600 ring-4 ring-indigo-500/20";
                    shadowClass = "shadow-md";
                  } else if (isDirectPrereq) {
                    borderColor = "border-amber-500 ring-2 ring-amber-500/20";
                    cardBg = "bg-amber-50/70 dark:bg-amber-950/30";
                  } else if (isDirectDep) {
                    borderColor = "border-indigo-500 ring-2 ring-indigo-500/20";
                    cardBg = "bg-indigo-50/70 dark:bg-indigo-950/30";
                  } else if (isAncestor) {
                    borderColor = "border-amber-300 dark:border-amber-700";
                  } else if (isDescendant) {
                    borderColor = "border-indigo-300 dark:border-indigo-700";
                  } else if (selectedSkillId !== null) {
                    opacity = 0.3;
                  }

                  return (
                    <g
                      key={`node-${node.skill_id}`}
                      transform={`translate(${pos.x - 85}, ${pos.y})`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedSkillId(node.skill_id === selectedSkillId ? null : node.skill_id);
                      }}
                      className="cursor-pointer"
                      style={{ opacity }}
                    >
                      <foreignObject width="174" height="50">
                        <div
                          className={`h-full w-full rounded-xl border ${borderColor} ${mStyle.accentBorder} ${cardBg} ${shadowClass} px-3 py-1.5 flex flex-col justify-between transition-all hover:border-indigo-400 select-none`}
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="text-xs font-bold text-slate-800 dark:text-slate-100 truncate" title={node.skill_name}>
                              {node.skill_name}
                            </span>
                            {node.knowledge_estimate !== null && node.observed_response_count > 0 && (
                              <span className={`text-[10px] font-bold px-1.5 rounded ${mStyle.badge}`}>
                                {Math.round(node.knowledge_estimate * 100)}%
                              </span>
                            )}
                          </div>
                          <div className="flex items-center justify-between text-[9px] text-slate-400 dark:text-slate-500">
                            <span className="truncate">{node.category}</span>
                            <div className="flex items-center gap-1 font-mono">
                              {node.direct_prerequisite_ids.length > 0 && (
                                <span className="text-amber-600 dark:text-amber-400">←{node.direct_prerequisite_ids.length}</span>
                              )}
                              {node.direct_dependent_ids.length > 0 && (
                                <span className="text-indigo-600 dark:text-indigo-400">→{node.direct_dependent_ids.length}</span>
                              )}
                            </div>
                          </div>
                        </div>
                      </foreignObject>
                    </g>
                  );
                })}
              </g>
            </svg>

            {/* Compact inline mastery hint (non-obscuring) */}
            <div className="absolute top-3 left-3 z-10 flex flex-wrap items-center gap-3 px-3 py-1.5 rounded-full bg-white/85 dark:bg-[#13141a]/85 backdrop-blur-sm border border-slate-200/80 dark:border-white/10 shadow-sm text-[11px] text-slate-600 dark:text-slate-300 pointer-events-none">
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-500" /> Strong</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-500" /> Developing</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-rose-500" /> Gap</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-slate-400" /> Unassessed</span>
              <span className="hidden sm:inline text-slate-400 dark:text-slate-500">· Scroll zoom · Drag pan · Click node</span>
            </div>

            {/* Collapsible Detailed Legend Popover */}
            {showLegend && (
              <div className="absolute top-12 right-3 z-20 w-64 bg-white/95 dark:bg-[#13141a]/95 backdrop-blur-sm p-3.5 rounded-2xl border border-slate-200 dark:border-white/10 shadow-lg text-xs space-y-2 pointer-events-auto">
                <div className="flex items-center justify-between">
                  <p className="font-bold text-slate-800 dark:text-slate-200">Mastery &amp; Edge Legend</p>
                  <button
                    onClick={() => setShowLegend(false)}
                    className="text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 text-xs font-bold px-1"
                  >
                    ✕
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-slate-600 dark:text-slate-400">
                  <div className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Strong (≥70%)</div>
                  <div className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Developing (50-69%)</div>
                  <div className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-rose-500" /> Gap (&lt;50%)</div>
                  <div className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-slate-400" /> Unassessed</div>
                </div>
                <div className="pt-1.5 border-t border-slate-100 dark:border-white/10 space-y-1 text-[11px] text-slate-600 dark:text-slate-400">
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-0.5 bg-slate-500 inline-block" /> Strict Prerequisite
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-0.5 border-t-2 border-dashed border-slate-400 inline-block" /> Recommended
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Right Detail Panel */}
          {selectedNode && (
            <aside className="w-80 sm:w-96 bg-white dark:bg-[#111520] border-l border-slate-200 dark:border-slate-800 p-6 flex flex-col h-full shadow-lg z-20 overflow-y-auto">
              <div className="flex items-start justify-between">
                <div>
                  <span className="inline-block text-[11px] font-semibold uppercase px-2 py-0.5 rounded-full bg-slate-100 dark:bg-white/10 text-slate-600 dark:text-slate-300 mb-1">
                    {selectedNode.category}
                  </span>
                  <h2 className="text-xl font-bold text-slate-900 dark:text-white">{selectedNode.skill_name}</h2>
                </div>
                <button
                  onClick={() => setSelectedSkillId(null)}
                  className="text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 text-lg leading-none p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-white/10"
                >
                  ✕
                </button>
              </div>

              <div className="mt-5 p-4 rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-200 dark:border-white/10">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wide">
                    Skill Twin Evidence
                  </span>
                  <span
                    className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                      selectedNode.evidence_status === "available"
                        ? "bg-emerald-100 dark:bg-emerald-900/30 text-emerald-800 dark:text-emerald-300"
                        : "bg-amber-100 dark:bg-amber-900/30 text-amber-800 dark:text-amber-300"
                    }`}
                  >
                    {selectedNode.evidence_status === "available" ? "Available" : "Insufficient"}
                  </span>
                </div>

                {selectedNode.evidence_status === "available" && selectedNode.knowledge_estimate !== null ? (
                  <div className="mt-2 space-y-1.5">
                    <div className="flex items-baseline justify-between">
                      <span className="text-2xl font-bold text-indigo-600 dark:text-indigo-400">
                        {Math.round(selectedNode.knowledge_estimate * 100)}%
                      </span>
                      <span className="text-xs text-slate-500 dark:text-slate-400">
                        ± {((selectedNode.uncertainty || 0) * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-slate-200 dark:bg-white/10 overflow-hidden">
                      <div
                        className="h-full bg-indigo-600 rounded-full"
                        style={{ width: `${Math.round(selectedNode.knowledge_estimate * 100)}%` }}
                      />
                    </div>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-1">
                      Based on {selectedNode.observed_response_count} verified response(s).
                    </p>
                  </div>
                ) : (
                  <p className="mt-2 text-xs text-slate-500 dark:text-slate-400 italic">
                    No verified response evidence recorded yet.
                  </p>
                )}
              </div>

              <div className="mt-6">
                <h3 className="text-xs font-bold text-amber-700 dark:text-amber-400 uppercase tracking-wide flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-amber-500" />
                  Direct Prerequisites ({selectedNode.direct_prerequisite_ids.length})
                </h3>
                {selectedNode.direct_prerequisite_ids.length === 0 ? (
                  <p className="text-xs text-slate-400 dark:text-slate-500 italic mt-2">Foundational skill with no prerequisites.</p>
                ) : (
                  <div className="space-y-2 mt-2">
                    {selectedNode.direct_prerequisite_ids.map((id) => {
                      const prereq = nodeMap.get(id);
                      if (!prereq) return null;
                      const edge = edges.find(
                        (e) => e.prerequisite_skill_id === id && e.dependent_skill_id === selectedNode.skill_id
                      );
                      return (
                        <div
                          key={`prereq-${id}`}
                          onClick={() => setSelectedSkillId(id)}
                          className="p-2.5 rounded-xl border border-amber-200 dark:border-amber-900/40 bg-amber-50/50 dark:bg-amber-950/20 hover:bg-amber-100/60 dark:hover:bg-amber-950/40 cursor-pointer transition-colors"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold text-amber-900 dark:text-amber-200">{prereq.skill_name}</span>
                            <RelBadge type={edge?.relationship_type} />
                          </div>
                          {edge?.description && (
                            <p className="text-[11px] text-slate-600 dark:text-slate-400 mt-1 leading-snug">{edge.description}</p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="mt-6">
                <h3 className="text-xs font-bold text-indigo-700 dark:text-indigo-400 uppercase tracking-wide flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-indigo-500" />
                  Downstream Dependents ({selectedNode.direct_dependent_ids.length})
                </h3>
                {selectedNode.direct_dependent_ids.length === 0 ? (
                  <p className="text-xs text-slate-400 dark:text-slate-500 italic mt-2">No downstream dependencies.</p>
                ) : (
                  <div className="space-y-2 mt-2">
                    {selectedNode.direct_dependent_ids.map((id) => {
                      const dep = nodeMap.get(id);
                      if (!dep) return null;
                      const edge = edges.find(
                        (e) => e.prerequisite_skill_id === selectedNode.skill_id && e.dependent_skill_id === id
                      );
                      return (
                        <div
                          key={`dep-${id}`}
                          onClick={() => setSelectedSkillId(id)}
                          className="p-2.5 rounded-xl border border-indigo-200 dark:border-indigo-900/40 bg-indigo-50/50 dark:bg-indigo-950/20 hover:bg-indigo-100/60 dark:hover:bg-indigo-950/40 cursor-pointer transition-colors"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold text-indigo-900 dark:text-indigo-200">{dep.skill_name}</span>
                            <RelBadge type={edge?.relationship_type} />
                          </div>
                          {edge?.description && (
                            <p className="text-[11px] text-slate-600 dark:text-slate-400 mt-1 leading-snug">{edge.description}</p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="mt-auto pt-6 border-t border-slate-100 dark:border-white/10 space-y-2">
                <Link
                  href={`/practice?skill_id=${selectedNode.skill_id}`}
                  className="w-full py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold text-center block transition-colors shadow-sm"
                >
                  Practice {selectedNode.skill_name} →
                </Link>
                <Link
                  href={`/root-cause?skill_id=${selectedNode.skill_id}`}
                  className="w-full py-2 px-4 rounded-xl border border-slate-200 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-white/5 text-xs font-semibold text-center block transition-colors"
                >
                  Inspect Root Cause →
                </Link>
              </div>
            </aside>
          )}
        </div>
      </div>
    </AppShell>
  );
}
