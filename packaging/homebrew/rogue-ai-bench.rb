# Homebrew formula for the jackson-cmd/homebrew-tap tap (copy to Formula/rogue-ai-bench.rb after a PyPI release;
# fill url and sha256 from https://pypi.org/project/rogue-ai-bench/#files). Install: brew install jackson-cmd/tap/rogue-ai-bench
class RogueAiBench < Formula
  include Language::Python::Virtualenv

  desc "Benchmark of real rogue-AI incidents: LLM-agent failures replicated beside matched controls"
  homepage "https://jackson-cmd.github.io/rogue-ai-bench/"
  url "https://files.pythonhosted.org/packages/source/r/rogue-ai-bench/rogue_ai_bench-0.1.1.tar.gz"
  sha256 "REPLACE_WITH_SDIST_SHA256"
  license "MIT"

  depends_on "python@3.13"

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/roguebench --version")
    assert_match "support_agent", shell_output("#{bin}/roguebench list")
  end
end
